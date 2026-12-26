/*
 * Chroma HUD Vulkan implicit layer — emits per-present timestamps over
 * loopback UDP (127.0.0.1:47891) whenever /dev/shm/chroma_hud.active exists.
 * Works with or without PRISM, Proton/Wine, FEX, and native Vulkan apps.
 *
 * License: GPL-3.0-or-later
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <netinet/in.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include <vulkan/vk_layer.h>
#include <vulkan/vulkan.h>

#define CHROMA_HUD_MAGIC 0x43484650u /* 'CHFP' */
#define CHROMA_HUD_PORT  47891
#define CHROMA_HUD_FLAG  "/dev/shm/chroma_hud.active"
#define MAX_INST 16
#define MAX_DEV  16
#define MAX_SC   64

struct chroma_fps_pkt {
   uint32_t magic;
   uint32_t pid;
   uint64_t ts_ns;
   uint32_t width;
   uint32_t height;
};

struct inst_slot {
   void *key;
   PFN_vkGetInstanceProcAddr next_gipa;
   PFN_vkDestroyInstance destroy_instance;
};

struct dev_slot {
   void *key;
   PFN_vkGetDeviceProcAddr next_gdpa;
   PFN_vkDestroyDevice destroy_device;
   PFN_vkCreateSwapchainKHR create_swapchain;
   PFN_vkDestroySwapchainKHR destroy_swapchain;
   PFN_vkQueuePresentKHR queue_present;
};

struct sc_slot {
   VkSwapchainKHR sc;
   uint32_t width;
   uint32_t height;
};

static pthread_mutex_t g_mtx = PTHREAD_MUTEX_INITIALIZER;
static struct inst_slot g_insts[MAX_INST];
static struct dev_slot g_devs[MAX_DEV];
static struct sc_slot g_scs[MAX_SC];

static int g_sock = -1;
static struct sockaddr_in g_dst;
static int g_skip_proc = -1;
static uint32_t g_pid = 0;
static _Atomic uint64_t g_last_check_ns = 0;
static _Atomic int g_hud_active = 0;

static uint64_t mono_ns(void)
{
   struct timespec ts;
   clock_gettime(CLOCK_MONOTONIC, &ts);
   return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static void init_sender_locked(void)
{
   if (g_skip_proc < 0) {
      g_skip_proc = 0;
      g_pid = (uint32_t)getpid();
      FILE *fp = fopen("/proc/self/comm", "r");
      if (fp) {
         char buf[64] = {0};
         if (fgets(buf, sizeof(buf), fp)) {
            buf[strcspn(buf, "\r\n")] = '\0';
            if (!strcmp(buf, "kwin_wayland") ||
                !strcmp(buf, "plasmashell") ||
                !strcmp(buf, "gamescope-wl") ||
                !strcmp(buf, "Xwayland")) {
               g_skip_proc = 1;
            }
         }
         fclose(fp);
      }
   }
   if (!g_skip_proc && g_sock < 0) {
      int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
      if (fd >= 0) {
         memset(&g_dst, 0, sizeof(g_dst));
         g_dst.sin_family = AF_INET;
         g_dst.sin_port = htons(CHROMA_HUD_PORT);
         g_dst.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
         g_sock = fd;
      }
   }
}

static void *dispatch_key(const void *obj)
{
   return obj ? *(void *const *)obj : NULL;
}

static struct inst_slot *find_inst_locked(void *key)
{
   for (int i = 0; i < MAX_INST; i++) {
      if (g_insts[i].key == key)
         return &g_insts[i];
   }
   return NULL;
}

static struct dev_slot *find_dev_locked(void *key)
{
   for (int i = 0; i < MAX_DEV; i++) {
      if (g_devs[i].key == key)
         return &g_devs[i];
   }
   return NULL;
}

static void record_swapchain_locked(VkSwapchainKHR sc, uint32_t w, uint32_t h)
{
   for (int i = 0; i < MAX_SC; i++) {
      if (g_scs[i].sc == sc || g_scs[i].sc == VK_NULL_HANDLE) {
         g_scs[i].sc = sc;
         g_scs[i].width = w;
         g_scs[i].height = h;
         return;
      }
   }
}

static void drop_swapchain_locked(VkSwapchainKHR sc)
{
   for (int i = 0; i < MAX_SC; i++) {
      if (g_scs[i].sc == sc) {
         g_scs[i].sc = VK_NULL_HANDLE;
         g_scs[i].width = 0;
         g_scs[i].height = 0;
         return;
      }
   }
}

static void lookup_swapchain_locked(VkSwapchainKHR sc, uint32_t *w, uint32_t *h)
{
   *w = 0;
   *h = 0;
   for (int i = 0; i < MAX_SC; i++) {
      if (g_scs[i].sc == sc) {
         *w = g_scs[i].width;
         *h = g_scs[i].height;
         return;
      }
   }
}

static VkResult VKAPI_CALL chroma_CreateInstance(
   const VkInstanceCreateInfo *pCreateInfo,
   const VkAllocationCallbacks *pAllocator,
   VkInstance *pInstance)
{
   VkLayerInstanceCreateInfo *chain = (VkLayerInstanceCreateInfo *)pCreateInfo->pNext;
   while (chain &&
          (chain->sType != VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO ||
           chain->function != VK_LAYER_LINK_INFO)) {
      chain = (VkLayerInstanceCreateInfo *)chain->pNext;
   }
   if (!chain || !chain->u.pLayerInfo)
      return VK_ERROR_INITIALIZATION_FAILED;

   PFN_vkGetInstanceProcAddr next_gipa = chain->u.pLayerInfo->pfnNextGetInstanceProcAddr;
   chain->u.pLayerInfo = chain->u.pLayerInfo->pNext;

   PFN_vkCreateInstance create_fn =
      (PFN_vkCreateInstance)next_gipa(VK_NULL_HANDLE, "vkCreateInstance");
   if (!create_fn)
      return VK_ERROR_INITIALIZATION_FAILED;

   VkResult res = create_fn(pCreateInfo, pAllocator, pInstance);
   if (res != VK_SUCCESS)
      return res;

   pthread_mutex_lock(&g_mtx);
   init_sender_locked();
   struct inst_slot *slot = find_inst_locked(NULL);
   if (slot) {
      slot->key = dispatch_key(*pInstance);
      slot->next_gipa = next_gipa;
      slot->destroy_instance =
         (PFN_vkDestroyInstance)next_gipa(*pInstance, "vkDestroyInstance");
   }
   pthread_mutex_unlock(&g_mtx);
   return res;
}

static void VKAPI_CALL chroma_DestroyInstance(
   VkInstance instance,
   const VkAllocationCallbacks *pAllocator)
{
   void *key = dispatch_key(instance);
   PFN_vkDestroyInstance fn = NULL;
   pthread_mutex_lock(&g_mtx);
   struct inst_slot *slot = find_inst_locked(key);
   if (slot) {
      fn = slot->destroy_instance;
      memset(slot, 0, sizeof(*slot));
   }
   pthread_mutex_unlock(&g_mtx);
   if (fn)
      fn(instance, pAllocator);
}

static VkResult VKAPI_CALL chroma_CreateDevice(
   VkPhysicalDevice physicalDevice,
   const VkDeviceCreateInfo *pCreateInfo,
   const VkAllocationCallbacks *pAllocator,
   VkDevice *pDevice)
{
   VkLayerDeviceCreateInfo *chain = (VkLayerDeviceCreateInfo *)pCreateInfo->pNext;
   while (chain &&
          (chain->sType != VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO ||
           chain->function != VK_LAYER_LINK_INFO)) {
      chain = (VkLayerDeviceCreateInfo *)chain->pNext;
   }
   if (!chain || !chain->u.pLayerInfo)
      return VK_ERROR_INITIALIZATION_FAILED;

   PFN_vkGetInstanceProcAddr next_gipa = chain->u.pLayerInfo->pfnNextGetInstanceProcAddr;
   PFN_vkGetDeviceProcAddr next_gdpa = chain->u.pLayerInfo->pfnNextGetDeviceProcAddr;
   chain->u.pLayerInfo = chain->u.pLayerInfo->pNext;

   PFN_vkCreateDevice create_fn =
      (PFN_vkCreateDevice)next_gipa(VK_NULL_HANDLE, "vkCreateDevice");
   if (!create_fn)
      return VK_ERROR_INITIALIZATION_FAILED;

   VkResult res = create_fn(physicalDevice, pCreateInfo, pAllocator, pDevice);
   if (res != VK_SUCCESS)
      return res;

   pthread_mutex_lock(&g_mtx);
   init_sender_locked();
   struct dev_slot *slot = find_dev_locked(NULL);
   if (slot) {
      slot->key = dispatch_key(*pDevice);
      slot->next_gdpa = next_gdpa;
      slot->destroy_device =
         (PFN_vkDestroyDevice)next_gdpa(*pDevice, "vkDestroyDevice");
      slot->create_swapchain =
         (PFN_vkCreateSwapchainKHR)next_gdpa(*pDevice, "vkCreateSwapchainKHR");
      slot->destroy_swapchain =
         (PFN_vkDestroySwapchainKHR)next_gdpa(*pDevice, "vkDestroySwapchainKHR");
      slot->queue_present =
         (PFN_vkQueuePresentKHR)next_gdpa(*pDevice, "vkQueuePresentKHR");
   }
   pthread_mutex_unlock(&g_mtx);
   return res;
}

static void VKAPI_CALL chroma_DestroyDevice(
   VkDevice device,
   const VkAllocationCallbacks *pAllocator)
{
   void *key = dispatch_key(device);
   PFN_vkDestroyDevice fn = NULL;
   pthread_mutex_lock(&g_mtx);
   struct dev_slot *slot = find_dev_locked(key);
   if (slot) {
      fn = slot->destroy_device;
      memset(slot, 0, sizeof(*slot));
   }
   pthread_mutex_unlock(&g_mtx);
   if (fn)
      fn(device, pAllocator);
}

static VkResult VKAPI_CALL chroma_CreateSwapchainKHR(
   VkDevice device,
   const VkSwapchainCreateInfoKHR *pCreateInfo,
   const VkAllocationCallbacks *pAllocator,
   VkSwapchainKHR *pSwapchain)
{
   void *key = dispatch_key(device);
   PFN_vkCreateSwapchainKHR fn = NULL;
   pthread_mutex_lock(&g_mtx);
   struct dev_slot *slot = find_dev_locked(key);
   if (slot)
      fn = slot->create_swapchain;
   pthread_mutex_unlock(&g_mtx);
   if (!fn)
      return VK_ERROR_INITIALIZATION_FAILED;

   VkResult res = fn(device, pCreateInfo, pAllocator, pSwapchain);
   if (res == VK_SUCCESS && pCreateInfo && pSwapchain) {
      pthread_mutex_lock(&g_mtx);
      record_swapchain_locked(*pSwapchain, pCreateInfo->imageExtent.width,
                              pCreateInfo->imageExtent.height);
      pthread_mutex_unlock(&g_mtx);
   }
   return res;
}

static void VKAPI_CALL chroma_DestroySwapchainKHR(
   VkDevice device,
   VkSwapchainKHR swapchain,
   const VkAllocationCallbacks *pAllocator)
{
   void *key = dispatch_key(device);
   PFN_vkDestroySwapchainKHR fn = NULL;
   pthread_mutex_lock(&g_mtx);
   struct dev_slot *slot = find_dev_locked(key);
   if (slot)
      fn = slot->destroy_swapchain;
   drop_swapchain_locked(swapchain);
   pthread_mutex_unlock(&g_mtx);
   if (fn)
      fn(device, swapchain, pAllocator);
}

static VkResult VKAPI_CALL chroma_QueuePresentKHR(
   VkQueue queue,
   const VkPresentInfoKHR *pPresentInfo)
{
   void *key = dispatch_key(queue);
   PFN_vkQueuePresentKHR fn = NULL;
   int fd = -1;
   uint32_t w = 0, h = 0;

   pthread_mutex_lock(&g_mtx);
   struct dev_slot *slot = find_dev_locked(key);
   if (slot)
      fn = slot->queue_present;
   if (!g_skip_proc && g_sock >= 0) {
      fd = g_sock;
      if (pPresentInfo && pPresentInfo->swapchainCount > 0 && pPresentInfo->pSwapchains)
         lookup_swapchain_locked(pPresentInfo->pSwapchains[0], &w, &h);
   }
   pthread_mutex_unlock(&g_mtx);

   if (!fn)
      return VK_ERROR_DEVICE_LOST;

   VkResult res = fn(queue, pPresentInfo);

   if (fd >= 0 && (res == VK_SUCCESS || res == VK_SUBOPTIMAL_KHR)) {
      uint64_t now = mono_ns();
      uint64_t prev = g_last_check_ns;
      if (now - prev > 500000000ULL) {
         g_last_check_ns = now;
         g_hud_active = (access(CHROMA_HUD_FLAG, F_OK) == 0) ? 1 : 0;
      }
      if (g_hud_active) {
         struct chroma_fps_pkt pkt = {
            .magic = CHROMA_HUD_MAGIC,
            .pid = g_pid,
            .ts_ns = now,
            .width = w,
            .height = h,
         };
         (void)sendto(fd, &pkt, sizeof(pkt), MSG_DONTWAIT,
                      (const struct sockaddr *)&g_dst, sizeof(g_dst));
      }
   }
   return res;
}

static PFN_vkVoidFunction VKAPI_CALL chroma_GetDeviceProcAddr(
   VkDevice device,
   const char *pName)
{
   if (!strcmp(pName, "vkGetDeviceProcAddr"))
      return (PFN_vkVoidFunction)chroma_GetDeviceProcAddr;
   if (!strcmp(pName, "vkDestroyDevice"))
      return (PFN_vkVoidFunction)chroma_DestroyDevice;
   if (!strcmp(pName, "vkCreateSwapchainKHR"))
      return (PFN_vkVoidFunction)chroma_CreateSwapchainKHR;
   if (!strcmp(pName, "vkDestroySwapchainKHR"))
      return (PFN_vkVoidFunction)chroma_DestroySwapchainKHR;
   if (!strcmp(pName, "vkQueuePresentKHR"))
      return (PFN_vkVoidFunction)chroma_QueuePresentKHR;

   PFN_vkGetDeviceProcAddr next = NULL;
   pthread_mutex_lock(&g_mtx);
   struct dev_slot *slot = find_dev_locked(dispatch_key(device));
   if (slot)
      next = slot->next_gdpa;
   pthread_mutex_unlock(&g_mtx);
   return next ? next(device, pName) : NULL;
}

static PFN_vkVoidFunction VKAPI_CALL chroma_GetInstanceProcAddr(
   VkInstance instance,
   const char *pName)
{
   if (!strcmp(pName, "vkGetInstanceProcAddr"))
      return (PFN_vkVoidFunction)chroma_GetInstanceProcAddr;
   if (!strcmp(pName, "vkCreateInstance"))
      return (PFN_vkVoidFunction)chroma_CreateInstance;
   if (!strcmp(pName, "vkDestroyInstance"))
      return (PFN_vkVoidFunction)chroma_DestroyInstance;
   if (!strcmp(pName, "vkCreateDevice"))
      return (PFN_vkVoidFunction)chroma_CreateDevice;
   if (!strcmp(pName, "vkGetDeviceProcAddr"))
      return (PFN_vkVoidFunction)chroma_GetDeviceProcAddr;

   PFN_vkGetInstanceProcAddr next = NULL;
   pthread_mutex_lock(&g_mtx);
   struct inst_slot *slot = find_inst_locked(dispatch_key(instance));
   if (slot)
      next = slot->next_gipa;
   pthread_mutex_unlock(&g_mtx);
   return next ? next(instance, pName) : NULL;
}

VKAPI_ATTR VkResult VKAPI_CALL vkNegotiateLoaderLayerInterfaceVersion(
   VkNegotiateLayerInterface *pVersionStruct)
{
   if (!pVersionStruct || pVersionStruct->sType != LAYER_NEGOTIATE_INTERFACE_STRUCT)
      return VK_ERROR_INITIALIZATION_FAILED;
   if (pVersionStruct->loaderLayerInterfaceVersion >= 2) {
      pVersionStruct->loaderLayerInterfaceVersion = 2;
      pVersionStruct->pfnGetInstanceProcAddr = chroma_GetInstanceProcAddr;
      pVersionStruct->pfnGetDeviceProcAddr = chroma_GetDeviceProcAddr;
      pVersionStruct->pfnGetPhysicalDeviceProcAddr = NULL;
      return VK_SUCCESS;
   }
   return VK_ERROR_INITIALIZATION_FAILED;
}
