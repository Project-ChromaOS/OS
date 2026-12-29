/*
 * ChromaOS PRISM Track B — FidelityFX Frame Generation DX12 Shim (Stage 1: Tracer + Passthrough Swapchain)
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * Replaces amd_fidelityfx_framegeneration_dx12.dll inside Wine/Proton DX12 games so
 * ChromaVK PRISM can receive true engine Motion Vectors, Depth, and HUD-less color
 * without triggering AMD's async-compute rb 2 hang on Adreno 830.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_5.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include <stdlib.h>

/* ---- FidelityFX API v2 binary ABI (MIT, AMD FidelityFX SDK) ---- */
typedef void*    ffxContext;
typedef uint32_t ffxReturnCode_t;
typedef uint64_t ffxStructType_t;

enum {
    FFX_API_RETURN_OK                     = 0,
    FFX_API_RETURN_ERROR                  = 1,
    FFX_API_RETURN_ERROR_UNKNOWN_DESCTYPE = 2,
    FFX_API_RETURN_ERROR_RUNTIME_ERROR    = 3,
    FFX_API_RETURN_ERROR_PARAMETER        = 6,
};

typedef struct ffxApiHeader {
    ffxStructType_t      type;
    struct ffxApiHeader* pNext;
} ffxApiHeader;

typedef struct ffxAllocationCallbacks {
    void* pUserData;
    void* (*alloc)(void*, uint64_t);
    void  (*dealloc)(void*, void*);
} ffxAllocationCallbacks;

typedef struct FfxApiDimensions2D  { uint32_t width, height; } FfxApiDimensions2D;
typedef struct FfxApiFloatCoords2D { float x, y; } FfxApiFloatCoords2D;
typedef struct FfxApiRect2D        { int32_t left, top, width, height; } FfxApiRect2D;
typedef struct FfxApiEffectMemoryUsage { uint64_t totalUsageInBytes, aliasableUsageInBytes; } FfxApiEffectMemoryUsage;

typedef struct FfxApiResourceDescription {
    uint32_t type, format, width, height, depth, mipCount, flags, usage;
} FfxApiResourceDescription;

typedef struct FfxApiResource {
    void*                     resource;
    FfxApiResourceDescription description;
    uint32_t                  state;
} FfxApiResource;

#define FFX_API_QUERY_DESC_TYPE_GET_VERSIONS          4u
#define FFX_API_DESC_TYPE_OVERRIDE_VERSION            5u
#define FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION  6u
#define FFX_API_CONFIGURE_DESC_TYPE_GLOBALDEBUG       7u

#define FFX_CREATE_FG                 0x00020001u
#define FFX_CONFIG_FG                 0x00020002u
#define FFX_DISPATCH_FG               0x00020003u
#define FFX_DISPATCH_FG_PREPARE       0x00020004u
#define FFX_CALLBACK_FG_PRESENT       0x00020005u
#define FFX_CONFIG_FG_KV              0x00020006u
#define FFX_QUERY_FG_MEM              0x00020007u
#define FFX_CONFIG_FG_DISTORTION      0x00020008u
#define FFX_CREATE_FG_HUDLESS         0x00020009u
#define FFX_DISPATCH_FG_PREP_CAMINFO  0x0002000au
#define FFX_QUERY_FG_MEM_V2           0x0002000bu
#define FFX_DISPATCH_FG_PREPARE_V2    0x0002000cu
#define FFX_CREATE_FG_VERSION         0x0002000eu

#define FFX_CREATE_FGSC_WRAP_DX12     0x00030001u
#define FFX_CONFIG_FGSC_REG_UI_DX12   0x00030002u
#define FFX_QUERY_FGSC_CMDL_DX12      0x00030003u
#define FFX_QUERY_FGSC_TEX_DX12       0x00030004u
#define FFX_CREATE_FGSC_NEW_DX12      0x00030005u
#define FFX_CREATE_FGSC_HWND_DX12     0x00030006u
#define FFX_DISPATCH_FGSC_WAIT_DX12   0x00030007u
#define FFX_CONFIG_FGSC_KV_DX12       0x00030008u
#define FFX_QUERY_FGSC_MEM_DX12       0x00030009u
#define FFX_QUERY_FGSC_MEM_DX12_V2    0x0003000au
#define FFX_CREATE_FGSC_VERSION_DX12  0x0003000bu

#define FFX_CREATE_BACKEND_DX12       0x00000002u

struct ffxQueryDescGetVersions {
    ffxApiHeader header;
    uint64_t     createDescType;
    void*        device;
    uint64_t*    outputCount;
    uint64_t*    versionIds;
    const char** versionNames;
};

struct ffxQueryGetProviderVersion {
    ffxApiHeader header;
    uint64_t     versionId;
    const char*  versionName;
};

struct ffxCreateBackendDX12Desc {
    ffxApiHeader  header;
    ID3D12Device* device;
};

struct ffxCreateContextDescFrameGeneration {
    ffxApiHeader       header;
    uint32_t           flags;
    FfxApiDimensions2D displaySize;
    FfxApiDimensions2D maxRenderSize;
    uint32_t           backBufferFormat;
};

struct ffxCreateContextDescFrameGenerationHudless {
    ffxApiHeader header;
    uint32_t     hudlessBackBufferFormat;
};

struct ffxCreateContextDescFrameGenerationVersion {
    ffxApiHeader header;
    uint32_t     version;
};

struct ffxCreateContextDescFGSCWrapDX12 {
    ffxApiHeader        header;
    IDXGISwapChain4**   swapchain;
    ID3D12CommandQueue* gameQueue;
};

struct ffxCreateContextDescFGSCNewDX12 {
    ffxApiHeader          header;
    IDXGISwapChain4**     swapchain;
    DXGI_SWAP_CHAIN_DESC* desc;
    IDXGIFactory*         dxgiFactory;
    ID3D12CommandQueue*   gameQueue;
};

struct ffxCreateContextDescFGSCHwndDX12 {
    ffxApiHeader                     header;
    IDXGISwapChain4**                swapchain;
    HWND                             hwnd;
    DXGI_SWAP_CHAIN_DESC1*           desc;
    DXGI_SWAP_CHAIN_FULLSCREEN_DESC* fullscreenDesc;
    IDXGIFactory*                    dxgiFactory;
    ID3D12CommandQueue*              gameQueue;
};

struct ffxCallbackDescFrameGenerationPresent {
    ffxApiHeader   header;
    void*          device;
    void*          commandList;
    FfxApiResource currentBackBuffer;
    FfxApiResource currentUI;
    FfxApiResource outputSwapChainBuffer;
    bool           isGeneratedFrame;
    uint64_t       frameID;
};

struct ffxDispatchDescFrameGeneration {
    ffxApiHeader   header;
    void*          commandList;
    FfxApiResource presentColor;
    FfxApiResource outputs[4];
    uint32_t       numGeneratedFrames;
    bool           reset;
    uint32_t       backbufferTransferFunction;
    float          minMaxLuminance[2];
    FfxApiRect2D   generationRect;
    uint64_t       frameID;
};

typedef ffxReturnCode_t (*FfxApiPresentCallbackFunc)(struct ffxCallbackDescFrameGenerationPresent*, void*);
typedef ffxReturnCode_t (*FfxApiFrameGenerationDispatchFunc)(struct ffxDispatchDescFrameGeneration*, void*);

struct ffxConfigureDescFrameGeneration {
    ffxApiHeader                      header;
    void*                             swapChain;
    FfxApiPresentCallbackFunc         presentCallback;
    void*                             presentCallbackUserContext;
    FfxApiFrameGenerationDispatchFunc frameGenerationCallback;
    void*                             frameGenerationCallbackUserContext;
    bool                              frameGenerationEnabled;
    bool                              allowAsyncWorkloads;
    FfxApiResource                    HUDLessColor;
    uint32_t                          flags;
    bool                              onlyPresentGenerated;
    FfxApiRect2D                      generationRect;
    uint64_t                          frameID;
};

struct ffxConfigureDescFGSCRegUiDX12 {
    ffxApiHeader   header;
    FfxApiResource uiResource;
    uint32_t       flags;
};

struct ffxQueryDescFGSCInterpCmdListDX12 {
    ffxApiHeader header;
    void**       pOutCommandList;
};

struct ffxQueryDescFGSCInterpTexDX12 {
    ffxApiHeader    header;
    FfxApiResource* pOutTexture;
};

struct ffxQueryDescFGMem {
    ffxApiHeader             header;
    FfxApiEffectMemoryUsage* gpuMemoryUsageFrameGeneration;
};

struct ffxQueryDescFGMemV2 {
    ffxApiHeader             header;
    void*                    device;
    FfxApiDimensions2D       maxRenderSize;
    FfxApiDimensions2D       displaySize;
    uint32_t                 createFlags;
    uint32_t                 dispatchFlags;
    uint32_t                 backBufferFormat;
    uint32_t                 hudlessBackBufferFormat;
    FfxApiEffectMemoryUsage* gpuMemoryUsageFrameGeneration;
};

struct ffxQueryDescFGSCMemDX12 {
    ffxApiHeader             header;
    FfxApiEffectMemoryUsage* gpuMemoryUsageFrameGenerationSwapchain;
};

struct ffxQueryDescFGSCMemDX12V2 {
    ffxApiHeader             header;
    void*                    device;
    FfxApiDimensions2D       displaySize;
    uint32_t                 backBufferFormat;
    uint32_t                 backBufferCount;
    FfxApiDimensions2D       uiResourceSize;
    uint32_t                 uiResourceFormat;
    uint32_t                 flags;
    FfxApiEffectMemoryUsage* gpuMemoryUsageFrameGenerationSwapchain;
};

struct ffxDispatchDescFGPrepare {
    ffxApiHeader        header;
    uint64_t            frameID;
    uint32_t            flags;
    void*               commandList;
    FfxApiDimensions2D  renderSize;
    FfxApiFloatCoords2D jitterOffset;
    FfxApiFloatCoords2D motionVectorScale;
    float               frameTimeDelta;
    bool                unused_reset;
    float               cameraNear;
    float               cameraFar;
    float               cameraFovAngleVertical;
    float               viewSpaceToMetersFactor;
    FfxApiResource      depth;
    FfxApiResource      motionVectors;
};

struct ffxDispatchDescFGPrepareV2 {
    ffxApiHeader        header;
    uint64_t            frameID;
    uint32_t            flags;
    void*               commandList;
    FfxApiDimensions2D  renderSize;
    FfxApiFloatCoords2D jitterOffset;
    FfxApiFloatCoords2D motionVectorScale;
    float               frameTimeDelta;
    bool                reset;
    float               cameraNear;
    float               cameraFar;
    float               cameraFovAngleVertical;
    float               viewSpaceToMetersFactor;
    FfxApiResource      depth;
    FfxApiResource      motionVectors;
    float               cameraPosition[3];
    float               cameraUp[3];
    float               cameraRight[3];
    float               cameraForward[3];
};

/* ---- Logging ---- */
static CRITICAL_SECTION g_log_cs;
static FILE* g_log = NULL;
static int g_log_enabled = -1;
static const uint64_t PRISM_FFX_VER_ID = 0x0000000000301007ULL; /* 3.1.7 */
static const char*    PRISM_FFX_VER_NAME = "3.1.7";

static void plog(const char* fmt, ...) {
    if (g_log_enabled < 0) {
        char buf[8] = {};
        DWORD n = GetEnvironmentVariableA("PRISM_FFX_LOG", buf, sizeof(buf));
        g_log_enabled = (n > 0 && buf[0] != '0') ? 1 : 0;
    }
    if (!g_log_enabled) return;
    EnterCriticalSection(&g_log_cs);
    if (!g_log) {
        g_log = fopen("Z:\\tmp\\prism_ffx.log", "a");
        if (!g_log) g_log = fopen("prism_ffx.log", "a");
    }
    if (g_log) {
        va_list ap;
        va_start(ap, fmt);
        vfprintf(g_log, fmt, ap);
        va_end(ap);
        fputc('\n', g_log);
        fflush(g_log);
    }
    LeaveCriticalSection(&g_log_cs);
}

static const char* res_fmt_str(uint32_t f) {
    static char buf[24];
    sprintf(buf, "%u", f);
    return buf;
}

static DXGI_FORMAT ffx_to_dxgi(uint32_t f) {
    switch (f) {
    case 3:  return DXGI_FORMAT_R32G32B32A32_FLOAT;
    case 4:  return DXGI_FORMAT_R16G16B16A16_FLOAT;
    case 10: return DXGI_FORMAT_R8G8B8A8_UNORM;
    case 12: return DXGI_FORMAT_R8G8B8A8_UNORM_SRGB;
    case 14: return DXGI_FORMAT_B8G8R8A8_UNORM;
    case 15: return DXGI_FORMAT_B8G8R8A8_UNORM_SRGB;
    case 16: return DXGI_FORMAT_R11G11B10_FLOAT;
    case 17: return DXGI_FORMAT_R10G10B10A2_UNORM;
    default: return DXGI_FORMAT_R8G8B8A8_UNORM;
    }
}

/* ---- Context structures ---- */
enum PrismCtxKind { CTX_FG = 1, CTX_FGSC = 2 };

struct PrismSwapChainWrapper;

struct PrismCtx {
    PrismCtxKind kind;
    ID3D12Device* dev;
    ID3D12CommandQueue* queue;
    uint32_t create_flags;
    FfxApiDimensions2D display_size;
    FfxApiDimensions2D max_render_size;
    uint32_t bb_fmt;
    uint32_t hudless_fmt;

    /* FG config */
    void* swapchain_ptr;
    FfxApiPresentCallbackFunc present_cb;
    void* present_cb_ctx;
    FfxApiFrameGenerationDispatchFunc fg_cb;
    void* fg_cb_ctx;
    bool fg_enabled;
    FfxApiResource hudless;
    FfxApiResource ui_res;
    uint32_t ui_flags;

    /* FGSC resources */
    PrismSwapChainWrapper* sc_wrap;
    ID3D12CommandAllocator* cmd_alloc;
    ID3D12GraphicsCommandList* cmd_list;
    ID3D12Resource* interp_tex;
    FfxApiResource interp_ffx_res;

    uint64_t prep_count;
    uint64_t fg_disp_count;
    uint64_t cfg_count;
};

static PrismCtx* g_last_fg_ctx = NULL;
static PrismCtx* g_last_fgsc_ctx = NULL;

/* ---- Track B zero-copy sentinel tag protocol (matches ChromaVK tu_clear_blit.cc) ---- */
#define PRISM_TB_SENTINEL_W 2041u
#define PRISM_TB_TAG_BASE   0x500u

struct PrismSentinel {
    ID3D12Device* dev;
    DXGI_FORMAT fmt;
    ID3D12Resource* res;
};
static PrismSentinel g_sentinels[16];
static int g_num_sentinels = 0;
static CRITICAL_SECTION g_tb_cs;

static ID3D12Resource* tb_get_sentinel(ID3D12Device* dev, DXGI_FORMAT fmt) {
    EnterCriticalSection(&g_tb_cs);
    for (int i = 0; i < g_num_sentinels; i++) {
        if (g_sentinels[i].dev == dev && g_sentinels[i].fmt == fmt) {
            ID3D12Resource* r = g_sentinels[i].res;
            LeaveCriticalSection(&g_tb_cs);
            return r;
        }
    }
    ID3D12Resource* out = NULL;
    if (g_num_sentinels < 16) {
        D3D12_HEAP_PROPERTIES hp = {};
        hp.Type = D3D12_HEAP_TYPE_DEFAULT;
        D3D12_RESOURCE_DESC rd = {};
        rd.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
        rd.Width = PRISM_TB_SENTINEL_W;
        rd.Height = 1;
        rd.DepthOrArraySize = 1;
        rd.MipLevels = 1;
        rd.Format = fmt;
        rd.SampleDesc.Count = 1;
        rd.Flags = D3D12_RESOURCE_FLAG_NONE;
        HRESULT hr = dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd,
                                                  D3D12_RESOURCE_STATE_COPY_DEST,
                                                  NULL, __uuidof(ID3D12Resource), (void**)&out);
        plog("[TB] CreateSentinel fmt=%u hr=0x%08lx res=%p", (unsigned)fmt, (unsigned long)hr, out);
        if (SUCCEEDED(hr) && out) {
            g_sentinels[g_num_sentinels++] = { dev, fmt, out };
        } else {
            out = NULL;
        }
    }
    LeaveCriticalSection(&g_tb_cs);
    return out;
}

static D3D12_RESOURCE_STATES ffx_state_to_d3d(uint32_t s) {
    if (s == (1u << 1)) return D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
    if (s == (1u << 2)) return D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    if (s == (1u << 3)) return D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE;
    if (s == ((1u << 2) | (1u << 3))) return D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE | D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE;
    if (s == (1u << 4)) return D3D12_RESOURCE_STATE_COPY_SOURCE;
    if (s == (1u << 5)) return D3D12_RESOURCE_STATE_COPY_DEST;
    if (s == (1u << 8)) return D3D12_RESOURCE_STATE_RENDER_TARGET;
    if (s == (1u << 9)) return D3D12_RESOURCE_STATE_DEPTH_WRITE;
    return D3D12_RESOURCE_STATE_COMMON;
}

static void tb_tag_resource(ID3D12GraphicsCommandList* cl, ID3D12Device* dev,
                            const FfxApiResource* r, uint32_t slot, uint32_t flags) {
    if (!cl || !dev || !r || !r->resource) return;
    ID3D12Resource* src = (ID3D12Resource*)r->resource;
    D3D12_RESOURCE_DESC sd = src->GetDesc();
    if (sd.Dimension != D3D12_RESOURCE_DIMENSION_TEXTURE2D || sd.Width < 128 || sd.Height < 64)
        return;
    ID3D12Resource* dst = tb_get_sentinel(dev, sd.Format);
    if (!dst) return;

    D3D12_RESOURCE_STATES st = ffx_state_to_d3d(r->state);
    bool need_bar = (st != D3D12_RESOURCE_STATE_COPY_SOURCE);
    if (need_bar) {
        D3D12_RESOURCE_BARRIER b = {};
        b.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        b.Transition.pResource = src;
        b.Transition.Subresource = 0;
        b.Transition.StateBefore = st;
        b.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
        cl->ResourceBarrier(1, &b);
    }

    D3D12_TEXTURE_COPY_LOCATION dl = {}, sl = {};
    dl.pResource = dst;
    dl.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
    dl.SubresourceIndex = 0;
    sl.pResource = src;
    sl.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
    sl.SubresourceIndex = 0;
    D3D12_BOX box = { 0, 0, 0, 1, 1, 1 };
    UINT dst_x = PRISM_TB_TAG_BASE | (slot & 0x3u) | (flags & 0x3cu);
    cl->CopyTextureRegion(&dl, dst_x, 0, 0, &sl, &box);

    if (need_bar) {
        D3D12_RESOURCE_BARRIER b = {};
        b.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        b.Transition.pResource = src;
        b.Transition.Subresource = 0;
        b.Transition.StateBefore = D3D12_RESOURCE_STATE_COPY_SOURCE;
        b.Transition.StateAfter = st;
        cl->ResourceBarrier(1, &b);
    }
}

static void tb_emit_prepare(PrismCtx* ctx, ID3D12GraphicsCommandList* cl,
                            const FfxApiResource* dep, const FfxApiResource* mv,
                            FfxApiDimensions2D ren, FfxApiFloatCoords2D mvScale, bool reset) {
    if (!ctx || !ctx->dev || !cl) return;
    bool depth_inv = (ctx->create_flags & (1u << 3)) != 0u;
    bool mv_in_px = (ren.width >= 64u) &&
                    (mvScale.x > 0.0f && mvScale.x <= 4.0f) &&
                    (mvScale.y > 0.0f && mvScale.y <= 4.0f);
    uint32_t fl = 0u;
    if (reset)     fl |= 0x04u;
    if (depth_inv) fl |= 0x08u;
    if (mv_in_px)  fl |= 0x10u;

    const FfxApiResource* ui = (ctx->ui_res.resource)
                             ? &ctx->ui_res
                             : ((g_last_fgsc_ctx && g_last_fgsc_ctx->ui_res.resource)
                                ? &g_last_fgsc_ctx->ui_res : NULL);

    static int once_tag = 0;
    static uint32_t last_ren_w = 0u, last_ren_h = 0u;
    if (!once_tag) {
        once_tag = 1;
        plog("[TB] First tag emit: depth_inv=%d mv_in_px=%d hl_st=0x%x dep_st=0x%x mv_st=0x%x ui=%p(st=0x%x)",
             (int)depth_inv, (int)mv_in_px,
             ctx->hudless.state, dep ? dep->state : 0u, mv ? mv->state : 0u,
             ui ? ui->resource : NULL, ui ? ui->state : 0u);
    }
    if (ren.width != last_ren_w || ren.height != last_ren_h) {
        if (last_ren_w != 0u)
            plog("[TB] DRS renderSize change: %ux%u -> %ux%u (zero-reset)",
                 last_ren_w, last_ren_h, ren.width, ren.height);
        last_ren_w = ren.width;
        last_ren_h = ren.height;
    }
    if (dep && dep->resource)
        tb_tag_resource(cl, ctx->dev, dep, 2u, fl);
    if (mv && mv->resource)
        tb_tag_resource(cl, ctx->dev, mv, 1u, fl);
    if (ctx->hudless.resource)
        tb_tag_resource(cl, ctx->dev, &ctx->hudless, 0u, fl);
    if (ui && ui->resource)
        tb_tag_resource(cl, ctx->dev, ui, 3u, fl);
}

/* ---- Thin IDXGISwapChain4 passthrough wrapper ---- */
struct PrismSwapChainWrapper : public IDXGISwapChain4 {
    LONG refs;
    IDXGISwapChain4* real;
    PrismCtx* fgsc_ctx;
    uint64_t present_count;

    PrismSwapChainWrapper(IDXGISwapChain4* r, PrismCtx* c)
        : refs(1), real(r), fgsc_ctx(c), present_count(0) {
        if (real) real->AddRef();
    }
    ~PrismSwapChainWrapper() {
        if (real) real->Release();
    }

    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        static int qi_log = 0;
        if (qi_log < 12) {
            qi_log++;
            plog("[SC] QI %08lx-%04x-%04x", (unsigned long)riid.Data1, riid.Data2, riid.Data3);
        }
        if (riid == __uuidof(IUnknown) ||
            riid == __uuidof(IDXGIObject) ||
            riid == __uuidof(IDXGIDeviceSubObject) ||
            riid == __uuidof(IDXGISwapChain) ||
            riid == __uuidof(IDXGISwapChain1) ||
            riid == __uuidof(IDXGISwapChain2) ||
            riid == __uuidof(IDXGISwapChain3) ||
            riid == __uuidof(IDXGISwapChain4)) {
            AddRef();
            *ppv = static_cast<IDXGISwapChain4*>(this);
            return S_OK;
        }
        return real->QueryInterface(riid, ppv);
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        LONG r = InterlockedIncrement(&refs);
        static int n = 0; if (n++ < 10) plog("[SC] AddRef -> %ld", r);
        return r;
    }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = InterlockedDecrement(&refs);
        static int n = 0; if (n++ < 10) plog("[SC] Release -> %ld", r);
        if (r == 0) delete this;
        return r;
    }

    /* IDXGIObject */
    HRESULT STDMETHODCALLTYPE SetPrivateData(REFGUID n, UINT sz, const void* d) override { return real->SetPrivateData(n, sz, d); }
    HRESULT STDMETHODCALLTYPE SetPrivateDataInterface(REFGUID n, const IUnknown* u) override { return real->SetPrivateDataInterface(n, u); }
    HRESULT STDMETHODCALLTYPE GetPrivateData(REFGUID n, UINT* sz, void* d) override { return real->GetPrivateData(n, sz, d); }
    HRESULT STDMETHODCALLTYPE GetParent(REFIID r, void** p) override { return real->GetParent(r, p); }

    /* IDXGIDeviceSubObject */
    HRESULT STDMETHODCALLTYPE GetDevice(REFIID r, void** p) override { return real->GetDevice(r, p); }

    /* IDXGISwapChain */
    HRESULT STDMETHODCALLTYPE Present(UINT SyncInterval, UINT Flags) override {
        present_count++;
        if (present_count <= 5 || (present_count % 120) == 0)
            plog("[FGSC] Present #%llu sync=%u flags=0x%x fg_en=%d",
                 (unsigned long long)present_count, SyncInterval, Flags,
                 g_last_fg_ctx ? (int)g_last_fg_ctx->fg_enabled : -1);
        return real->Present(SyncInterval, Flags);
    }
    HRESULT STDMETHODCALLTYPE GetBuffer(UINT b, REFIID r, void** s) override { return real->GetBuffer(b, r, s); }
    HRESULT STDMETHODCALLTYPE SetFullscreenState(BOOL f, IDXGIOutput* t) override { return real->SetFullscreenState(f, t); }
    HRESULT STDMETHODCALLTYPE GetFullscreenState(BOOL* f, IDXGIOutput** t) override { return real->GetFullscreenState(f, t); }
    HRESULT STDMETHODCALLTYPE GetDesc(DXGI_SWAP_CHAIN_DESC* d) override { return real->GetDesc(d); }
    HRESULT STDMETHODCALLTYPE ResizeBuffers(UINT c, UINT w, UINT h, DXGI_FORMAT f, UINT fl) override {
        plog("[FGSC] ResizeBuffers c=%u %ux%u fmt=%u flags=0x%x", c, w, h, (unsigned)f, fl);
        return real->ResizeBuffers(c, w, h, f, fl);
    }
    HRESULT STDMETHODCALLTYPE ResizeTarget(const DXGI_MODE_DESC* p) override { return real->ResizeTarget(p); }
    HRESULT STDMETHODCALLTYPE GetContainingOutput(IDXGIOutput** o) override { return real->GetContainingOutput(o); }
    HRESULT STDMETHODCALLTYPE GetFrameStatistics(DXGI_FRAME_STATISTICS* s) override { return real->GetFrameStatistics(s); }
    HRESULT STDMETHODCALLTYPE GetLastPresentCount(UINT* p) override { return real->GetLastPresentCount(p); }

    /* IDXGISwapChain1 */
    HRESULT STDMETHODCALLTYPE GetDesc1(DXGI_SWAP_CHAIN_DESC1* d) override { return real->GetDesc1(d); }
    HRESULT STDMETHODCALLTYPE GetFullscreenDesc(DXGI_SWAP_CHAIN_FULLSCREEN_DESC* d) override { return real->GetFullscreenDesc(d); }
    HRESULT STDMETHODCALLTYPE GetHwnd(HWND* h) override { return real->GetHwnd(h); }
    HRESULT STDMETHODCALLTYPE GetCoreWindow(REFIID r, void** p) override { return real->GetCoreWindow(r, p); }
    HRESULT STDMETHODCALLTYPE Present1(UINT SyncInterval, UINT PresentFlags, const DXGI_PRESENT_PARAMETERS* p) override {
        present_count++;
        if (present_count <= 5 || (present_count % 120) == 0)
            plog("[FGSC] Present1 #%llu sync=%u flags=0x%x fg_en=%d",
                 (unsigned long long)present_count, SyncInterval, PresentFlags,
                 g_last_fg_ctx ? (int)g_last_fg_ctx->fg_enabled : -1);
        return real->Present1(SyncInterval, PresentFlags, p);
    }
    BOOL STDMETHODCALLTYPE IsTemporaryMonoSupported() override { return real->IsTemporaryMonoSupported(); }
    HRESULT STDMETHODCALLTYPE GetRestrictToOutput(IDXGIOutput** o) override { return real->GetRestrictToOutput(o); }
    HRESULT STDMETHODCALLTYPE SetBackgroundColor(const DXGI_RGBA* c) override { return real->SetBackgroundColor(c); }
    HRESULT STDMETHODCALLTYPE GetBackgroundColor(DXGI_RGBA* c) override { return real->GetBackgroundColor(c); }
    HRESULT STDMETHODCALLTYPE SetRotation(DXGI_MODE_ROTATION r) override { return real->SetRotation(r); }
    HRESULT STDMETHODCALLTYPE GetRotation(DXGI_MODE_ROTATION* r) override { return real->GetRotation(r); }

    /* IDXGISwapChain2 */
    HRESULT STDMETHODCALLTYPE SetSourceSize(UINT w, UINT h) override { return real->SetSourceSize(w, h); }
    HRESULT STDMETHODCALLTYPE GetSourceSize(UINT* w, UINT* h) override { return real->GetSourceSize(w, h); }
    HRESULT STDMETHODCALLTYPE SetMaximumFrameLatency(UINT m) override { return real->SetMaximumFrameLatency(m); }
    HRESULT STDMETHODCALLTYPE GetMaximumFrameLatency(UINT* m) override { return real->GetMaximumFrameLatency(m); }
    HANDLE  STDMETHODCALLTYPE GetFrameLatencyWaitableObject() override { return real->GetFrameLatencyWaitableObject(); }
    HRESULT STDMETHODCALLTYPE SetMatrixTransform(const DXGI_MATRIX_3X2_F* m) override { return real->SetMatrixTransform(m); }
    HRESULT STDMETHODCALLTYPE GetMatrixTransform(DXGI_MATRIX_3X2_F* m) override { return real->GetMatrixTransform(m); }

    /* IDXGISwapChain3 */
    UINT STDMETHODCALLTYPE GetCurrentBackBufferIndex() override { return real->GetCurrentBackBufferIndex(); }
    HRESULT STDMETHODCALLTYPE CheckColorSpaceSupport(DXGI_COLOR_SPACE_TYPE c, UINT* s) override { return real->CheckColorSpaceSupport(c, s); }
    HRESULT STDMETHODCALLTYPE SetColorSpace1(DXGI_COLOR_SPACE_TYPE c) override { return real->SetColorSpace1(c); }
    HRESULT STDMETHODCALLTYPE ResizeBuffers1(UINT c, UINT w, UINT h, DXGI_FORMAT f, UINT fl, const UINT* n, IUnknown* const* q) override {
        plog("[FGSC] ResizeBuffers1 c=%u %ux%u fmt=%u flags=0x%x", c, w, h, (unsigned)f, fl);
        return real->ResizeBuffers1(c, w, h, f, fl, n, q);
    }

    /* IDXGISwapChain4 */
    HRESULT STDMETHODCALLTYPE SetHDRMetaData(DXGI_HDR_METADATA_TYPE t, UINT sz, void* m) override { return real->SetHDRMetaData(t, sz, m); }
};

static void fgsc_ensure_helper_resources(PrismCtx* ctx, uint32_t w, uint32_t h, DXGI_FORMAT fmt) {
    if (!ctx->dev && ctx->queue)
        ctx->queue->GetDevice(__uuidof(ID3D12Device), (void**)&ctx->dev);
    if (!ctx->dev) return;
    if (!ctx->cmd_alloc) {
        HRESULT hr = ctx->dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, __uuidof(ID3D12CommandAllocator), (void**)&ctx->cmd_alloc);
        plog("[FGSC] CreateCommandAllocator hr=0x%08lx", (unsigned long)hr);
    }
    if (ctx->cmd_alloc && !ctx->cmd_list) {
        HRESULT hr = ctx->dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, ctx->cmd_alloc, NULL, __uuidof(ID3D12GraphicsCommandList), (void**)&ctx->cmd_list);
        if (SUCCEEDED(hr)) ctx->cmd_list->Close();
        plog("[FGSC] CreateCommandList hr=0x%08lx", (unsigned long)hr);
    }
    if (!ctx->interp_tex && w > 0 && h > 0) {
        D3D12_HEAP_PROPERTIES hp = {};
        hp.Type = D3D12_HEAP_TYPE_DEFAULT;
        D3D12_RESOURCE_DESC rd = {};
        rd.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D;
        rd.Width = w;
        rd.Height = h;
        rd.DepthOrArraySize = 1;
        rd.MipLevels = 1;
        rd.Format = fmt;
        rd.SampleDesc.Count = 1;
        rd.Flags = D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS | D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
        HRESULT hr = ctx->dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &rd, D3D12_RESOURCE_STATE_COMMON, NULL, __uuidof(ID3D12Resource), (void**)&ctx->interp_tex);
        plog("[FGSC] Create interp_tex %ux%u fmt=%u hr=0x%08lx", w, h, (unsigned)fmt, (unsigned long)hr);
        if (SUCCEEDED(hr)) {
            ctx->interp_ffx_res.resource = ctx->interp_tex;
            ctx->interp_ffx_res.description.type = 2; /* TEXTURE2D */
            ctx->interp_ffx_res.description.width = w;
            ctx->interp_ffx_res.description.height = h;
            ctx->interp_ffx_res.description.depth = 1;
            ctx->interp_ffx_res.description.mipCount = 1;
            ctx->interp_ffx_res.state = (1u << 1); /* UAV */
        }
    }
}

extern "C" {

__declspec(dllexport) ffxReturnCode_t ffxQuery(ffxContext* context, ffxApiHeader* desc) {
    if (!desc) return FFX_API_RETURN_ERROR_PARAMETER;
    for (ffxApiHeader* h = desc; h; h = h->pNext) {
        switch ((uint32_t)h->type) {
        case FFX_API_QUERY_DESC_TYPE_GET_VERSIONS: {
            auto* q = reinterpret_cast<ffxQueryDescGetVersions*>(h);
            plog("[FFX] Query GET_VERSIONS createDescType=0x%llx dev=%p countIn=%llu ids=%p names=%p",
                 (unsigned long long)q->createDescType, q->device,
                 q->outputCount ? (unsigned long long)*q->outputCount : 0ULL,
                 q->versionIds, q->versionNames);
            if (!q->outputCount) return FFX_API_RETURN_ERROR_PARAMETER;
            bool ok = (q->createDescType == FFX_CREATE_FG ||
                       q->createDescType == FFX_CREATE_FGSC_WRAP_DX12 ||
                       q->createDescType == FFX_CREATE_FGSC_NEW_DX12 ||
                       q->createDescType == FFX_CREATE_FGSC_HWND_DX12);
            if (!ok) { *q->outputCount = 0; return FFX_API_RETURN_OK; }
            if (*q->outputCount == 0 || (!q->versionIds && !q->versionNames)) {
                *q->outputCount = 1;
                return FFX_API_RETURN_OK;
            }
            if (q->versionIds)   q->versionIds[0]   = PRISM_FFX_VER_ID;
            if (q->versionNames) q->versionNames[0] = PRISM_FFX_VER_NAME;
            *q->outputCount = 1;
            break;
        }
        case FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION: {
            auto* q = reinterpret_cast<ffxQueryGetProviderVersion*>(h);
            q->versionId = PRISM_FFX_VER_ID;
            q->versionName = PRISM_FFX_VER_NAME;
            plog("[FFX] Query GET_PROVIDER_VERSION ctx=%p", context ? *context : NULL);
            break;
        }
        case FFX_QUERY_FG_MEM: {
            auto* q = reinterpret_cast<ffxQueryDescFGMem*>(h);
            if (q->gpuMemoryUsageFrameGeneration) { q->gpuMemoryUsageFrameGeneration->totalUsageInBytes = 0; q->gpuMemoryUsageFrameGeneration->aliasableUsageInBytes = 0; }
            plog("[FFX] Query FG_MEM");
            break;
        }
        case FFX_QUERY_FG_MEM_V2: {
            auto* q = reinterpret_cast<ffxQueryDescFGMemV2*>(h);
            if (q->gpuMemoryUsageFrameGeneration) { q->gpuMemoryUsageFrameGeneration->totalUsageInBytes = 0; q->gpuMemoryUsageFrameGeneration->aliasableUsageInBytes = 0; }
            plog("[FFX] Query FG_MEM_V2 disp=%ux%u fmt=%u hud=%u", q->displaySize.width, q->displaySize.height, q->backBufferFormat, q->hudlessBackBufferFormat);
            break;
        }
        case FFX_QUERY_FGSC_MEM_DX12: {
            auto* q = reinterpret_cast<ffxQueryDescFGSCMemDX12*>(h);
            if (q->gpuMemoryUsageFrameGenerationSwapchain) { q->gpuMemoryUsageFrameGenerationSwapchain->totalUsageInBytes = 0; q->gpuMemoryUsageFrameGenerationSwapchain->aliasableUsageInBytes = 0; }
            plog("[FFX] Query FGSC_MEM");
            break;
        }
        case FFX_QUERY_FGSC_MEM_DX12_V2: {
            auto* q = reinterpret_cast<ffxQueryDescFGSCMemDX12V2*>(h);
            if (q->gpuMemoryUsageFrameGenerationSwapchain) { q->gpuMemoryUsageFrameGenerationSwapchain->totalUsageInBytes = 0; q->gpuMemoryUsageFrameGenerationSwapchain->aliasableUsageInBytes = 0; }
            plog("[FFX] Query FGSC_MEM_V2 disp=%ux%u fmt=%u bbCount=%u", q->displaySize.width, q->displaySize.height, q->backBufferFormat, q->backBufferCount);
            break;
        }
        case FFX_QUERY_FGSC_CMDL_DX12: {
            auto* q = reinterpret_cast<ffxQueryDescFGSCInterpCmdListDX12*>(h);
            PrismCtx* ctx = (context && *context) ? (PrismCtx*)*context : g_last_fgsc_ctx;
            if (ctx) {
                fgsc_ensure_helper_resources(ctx, ctx->display_size.width, ctx->display_size.height, ffx_to_dxgi(ctx->bb_fmt));
                if (q->pOutCommandList) *q->pOutCommandList = ctx->cmd_list;
            }
            plog("[FFX] Query FGSC_CMDL -> %p", (q->pOutCommandList ? *q->pOutCommandList : NULL));
            break;
        }
        case FFX_QUERY_FGSC_TEX_DX12: {
            auto* q = reinterpret_cast<ffxQueryDescFGSCInterpTexDX12*>(h);
            PrismCtx* ctx = (context && *context) ? (PrismCtx*)*context : g_last_fgsc_ctx;
            if (ctx) {
                fgsc_ensure_helper_resources(ctx, ctx->display_size.width, ctx->display_size.height, ffx_to_dxgi(ctx->bb_fmt));
                if (q->pOutTexture) *q->pOutTexture = ctx->interp_ffx_res;
            }
            plog("[FFX] Query FGSC_TEX -> %p", (ctx ? ctx->interp_tex : NULL));
            break;
        }
        default:
            plog("[FFX] Query UNKNOWN type=0x%llx", (unsigned long long)h->type);
            break;
        }
    }
    return FFX_API_RETURN_OK;
}

__declspec(dllexport) ffxReturnCode_t ffxCreateContext(ffxContext* context, ffxApiHeader* desc, const ffxAllocationCallbacks* /*memCb*/) {
    if (!context || !desc) return FFX_API_RETURN_ERROR_PARAMETER;
    PrismCtx* ctx = new PrismCtx();
    memset(ctx, 0, sizeof(*ctx));
    ctx->kind = CTX_FG;
    for (ffxApiHeader* h = desc; h; h = h->pNext) {
        switch ((uint32_t)h->type) {
        case FFX_CREATE_BACKEND_DX12: {
            auto* b = reinterpret_cast<ffxCreateBackendDX12Desc*>(h);
            ctx->dev = b->device;
            plog("[FFX] Create BACKEND_DX12 dev=%p", b->device);
            break;
        }
        case FFX_CREATE_FG: {
            auto* fg = reinterpret_cast<ffxCreateContextDescFrameGeneration*>(h);
            ctx->kind = CTX_FG;
            ctx->create_flags = fg->flags;
            ctx->display_size = fg->displaySize;
            ctx->max_render_size = fg->maxRenderSize;
            ctx->bb_fmt = fg->backBufferFormat;
            g_last_fg_ctx = ctx;
            plog("[FFX] Create FG flags=0x%x disp=%ux%u maxRen=%ux%u bbFmt=%u",
                 fg->flags, fg->displaySize.width, fg->displaySize.height,
                 fg->maxRenderSize.width, fg->maxRenderSize.height, fg->backBufferFormat);
            break;
        }
        case FFX_CREATE_FG_HUDLESS: {
            auto* hl = reinterpret_cast<ffxCreateContextDescFrameGenerationHudless*>(h);
            ctx->hudless_fmt = hl->hudlessBackBufferFormat;
            plog("[FFX] Create FG_HUDLESS fmt=%u", hl->hudlessBackBufferFormat);
            break;
        }
        case FFX_CREATE_FG_VERSION: {
            auto* v = reinterpret_cast<ffxCreateContextDescFrameGenerationVersion*>(h);
            plog("[FFX] Create FG_VERSION ver=0x%x", v->version);
            break;
        }
        case FFX_CREATE_FGSC_WRAP_DX12: {
            auto* w = reinterpret_cast<ffxCreateContextDescFGSCWrapDX12*>(h);
            ctx->kind = CTX_FGSC;
            ctx->queue = w->gameQueue;
            g_last_fgsc_ctx = ctx;
            IDXGISwapChain4* real = (w->swapchain ? *w->swapchain : NULL);
            plog("[FFX] Create FGSC_WRAP_DX12 sc=%p queue=%p", real, w->gameQueue);
            if (real) {
                plog("[FFX] FGSC_WRAP calling GetDesc1 on real=%p", real);
                DXGI_SWAP_CHAIN_DESC1 d1 = {};
                HRESULT hr_d = real->GetDesc1(&d1);
                plog("[FFX] FGSC_WRAP GetDesc1 hr=0x%08lx %ux%u fmt=%u", (unsigned long)hr_d, d1.Width, d1.Height, (unsigned)d1.Format);
                if (SUCCEEDED(hr_d)) {
                    ctx->display_size = { d1.Width, d1.Height };
                    ctx->bb_fmt = (uint32_t)d1.Format;
                }
                ctx->sc_wrap = new PrismSwapChainWrapper(real, ctx);
                ctx->sc_wrap->AddRef(); /* extra ref: CP2077 calls Release() on *w->swapchain after wrap */
                *w->swapchain = ctx->sc_wrap;
                plog("[FFX] FGSC_WRAP returned wrap=%p (refs=2)", ctx->sc_wrap);
            }
            break;
        }
        case FFX_CREATE_FGSC_NEW_DX12: {
            auto* n = reinterpret_cast<ffxCreateContextDescFGSCNewDX12*>(h);
            ctx->kind = CTX_FGSC;
            ctx->queue = n->gameQueue;
            g_last_fgsc_ctx = ctx;
            IDXGISwapChain* base = NULL;
            HRESULT hr = n->dxgiFactory->CreateSwapChain(n->gameQueue, n->desc, &base);
            plog("[FFX] Create FGSC_NEW_DX12 hr=0x%08lx %ux%u", (unsigned long)hr, n->desc->BufferDesc.Width, n->desc->BufferDesc.Height);
            if (FAILED(hr) || !base) { delete ctx; return FFX_API_RETURN_ERROR_RUNTIME_ERROR; }
            IDXGISwapChain4* sc4 = NULL;
            base->QueryInterface(__uuidof(IDXGISwapChain4), (void**)&sc4);
            base->Release();
            ctx->display_size = { n->desc->BufferDesc.Width, n->desc->BufferDesc.Height };
            ctx->bb_fmt = (uint32_t)n->desc->BufferDesc.Format;
            ctx->sc_wrap = new PrismSwapChainWrapper(sc4, ctx);
            if (sc4) sc4->Release();
            *n->swapchain = ctx->sc_wrap;
            break;
        }
        case FFX_CREATE_FGSC_HWND_DX12: {
            auto* hw = reinterpret_cast<ffxCreateContextDescFGSCHwndDX12*>(h);
            ctx->kind = CTX_FGSC;
            ctx->queue = hw->gameQueue;
            g_last_fgsc_ctx = ctx;
            IDXGIFactory2* fac2 = NULL;
            HRESULT hr = hw->dxgiFactory->QueryInterface(__uuidof(IDXGIFactory2), (void**)&fac2);
            IDXGISwapChain1* sc1 = NULL;
            if (SUCCEEDED(hr) && fac2) {
                hr = fac2->CreateSwapChainForHwnd(hw->gameQueue, hw->hwnd, hw->desc, hw->fullscreenDesc, NULL, &sc1);
                fac2->Release();
            }
            plog("[FFX] Create FGSC_HWND_DX12 hr=0x%08lx %ux%u fmt=%u", (unsigned long)hr, hw->desc->Width, hw->desc->Height, (unsigned)hw->desc->Format);
            if (FAILED(hr) || !sc1) { delete ctx; return FFX_API_RETURN_ERROR_RUNTIME_ERROR; }
            IDXGISwapChain4* sc4 = NULL;
            sc1->QueryInterface(__uuidof(IDXGISwapChain4), (void**)&sc4);
            sc1->Release();
            ctx->display_size = { hw->desc->Width, hw->desc->Height };
            ctx->bb_fmt = (uint32_t)hw->desc->Format;
            ctx->sc_wrap = new PrismSwapChainWrapper(sc4, ctx);
            if (sc4) sc4->Release();
            *hw->swapchain = ctx->sc_wrap;
            break;
        }
        case FFX_API_DESC_TYPE_OVERRIDE_VERSION:
            break;
        default:
            plog("[FFX] Create extra type=0x%llx", (unsigned long long)h->type);
            break;
        }
    }
    *context = ctx;
    plog("[FFX] CreateContext OK ctx=%p kind=%d", ctx, (int)ctx->kind);
    return FFX_API_RETURN_OK;
}

__declspec(dllexport) ffxReturnCode_t ffxDestroyContext(ffxContext* context, const ffxAllocationCallbacks* /*memCb*/) {
    if (!context || !*context) return FFX_API_RETURN_OK;
    PrismCtx* ctx = (PrismCtx*)*context;
    plog("[FFX] DestroyContext ctx=%p kind=%d", ctx, (int)ctx->kind);
    if (ctx == g_last_fg_ctx) g_last_fg_ctx = NULL;
    if (ctx == g_last_fgsc_ctx) g_last_fgsc_ctx = NULL;
    if (ctx->sc_wrap) { ctx->sc_wrap->Release(); ctx->sc_wrap = NULL; }
    if (ctx->interp_tex) ctx->interp_tex->Release();
    if (ctx->cmd_list) ctx->cmd_list->Release();
    if (ctx->cmd_alloc) ctx->cmd_alloc->Release();
    delete ctx;
    *context = NULL;
    return FFX_API_RETURN_OK;
}

__declspec(dllexport) ffxReturnCode_t ffxConfigure(ffxContext* context, const ffxApiHeader* desc) {
    if (!desc) return FFX_API_RETURN_ERROR_PARAMETER;
    PrismCtx* ctx = (context && *context) ? (PrismCtx*)*context : NULL;
    for (const ffxApiHeader* h = desc; h; h = h->pNext) {
        switch ((uint32_t)h->type) {
        case FFX_CONFIG_FG: {
            auto* c = reinterpret_cast<const ffxConfigureDescFrameGeneration*>(h);
            if (ctx) {
                ctx->cfg_count++;
                ctx->swapchain_ptr = c->swapChain;
                ctx->present_cb = c->presentCallback;
                ctx->present_cb_ctx = c->presentCallbackUserContext;
                ctx->fg_cb = c->frameGenerationCallback;
                ctx->fg_cb_ctx = c->frameGenerationCallbackUserContext;
                ctx->fg_enabled = c->frameGenerationEnabled;
                ctx->hudless = c->HUDLessColor;
                if (ctx->cfg_count <= 5 || (ctx->cfg_count % 120) == 0)
                    plog("[FFX] Config FG #%llu en=%d async=%d onlyGen=%d flags=0x%x sc=%p presCb=%p fgCb=%p hudless=%p(%ux%u fmt=%s st=0x%x) fid=%llu",
                         (unsigned long long)ctx->cfg_count, (int)c->frameGenerationEnabled,
                         (int)c->allowAsyncWorkloads, (int)c->onlyPresentGenerated, c->flags,
                         c->swapChain, (void*)c->presentCallback, (void*)c->frameGenerationCallback,
                         c->HUDLessColor.resource, c->HUDLessColor.description.width, c->HUDLessColor.description.height,
                         res_fmt_str(c->HUDLessColor.description.format), c->HUDLessColor.state, (unsigned long long)c->frameID);
            }
            break;
        }
        case FFX_CONFIG_FGSC_REG_UI_DX12: {
            auto* u = reinterpret_cast<const ffxConfigureDescFGSCRegUiDX12*>(h);
            if (ctx) {
                ctx->ui_res = u->uiResource;
                ctx->ui_flags = u->flags;
            }
            plog("[FFX] Config FGSC_REG_UI ui=%p(%ux%u fmt=%u) flags=0x%x",
                 u->uiResource.resource, u->uiResource.description.width, u->uiResource.description.height,
                 u->uiResource.description.format, u->flags);
            break;
        }
        case FFX_CONFIG_FG_KV:
        case FFX_CONFIG_FGSC_KV_DX12:
        case FFX_API_CONFIGURE_DESC_TYPE_GLOBALDEBUG:
            break;
        default:
            plog("[FFX] Config UNKNOWN type=0x%llx", (unsigned long long)h->type);
            break;
        }
    }
    return FFX_API_RETURN_OK;
}

__declspec(dllexport) ffxReturnCode_t ffxDispatch(ffxContext* context, const ffxApiHeader* desc) {
    if (!desc) return FFX_API_RETURN_ERROR_PARAMETER;
    PrismCtx* ctx = (context && *context) ? (PrismCtx*)*context : NULL;
    for (const ffxApiHeader* h = desc; h; h = h->pNext) {
        switch ((uint32_t)h->type) {
        case FFX_DISPATCH_FG_PREPARE: {
            auto* p = reinterpret_cast<const ffxDispatchDescFGPrepare*>(h);
            if (ctx) ctx->prep_count++;
            if (!ctx || ctx->prep_count <= 5 || (ctx->prep_count % 120) == 0)
                plog("[FFX] Dispatch PREPARE fid=%llu cmd=%p ren=%ux%u mvScale=(%.3f,%.3f) jit=(%.3f,%.3f) dt=%.2f near=%.3f far=%.1f dep=%p(%ux%u fmt=%u st=0x%x) mv=%p(%ux%u fmt=%u st=0x%x)",
                     (unsigned long long)p->frameID, p->commandList, p->renderSize.width, p->renderSize.height,
                     p->motionVectorScale.x, p->motionVectorScale.y, p->jitterOffset.x, p->jitterOffset.y,
                     p->frameTimeDelta, p->cameraNear, p->cameraFar,
                     p->depth.resource, p->depth.description.width, p->depth.description.height, p->depth.description.format, p->depth.state,
                     p->motionVectors.resource, p->motionVectors.description.width, p->motionVectors.description.height, p->motionVectors.description.format, p->motionVectors.state);
            if (ctx && ctx->fg_enabled && p->commandList)
                tb_emit_prepare(ctx, (ID3D12GraphicsCommandList*)p->commandList,
                                &p->depth, &p->motionVectors, p->renderSize, p->motionVectorScale, false);
            break;
        }
        case FFX_DISPATCH_FG_PREPARE_V2: {
            auto* p = reinterpret_cast<const ffxDispatchDescFGPrepareV2*>(h);
            if (ctx) ctx->prep_count++;
            if (!ctx || ctx->prep_count <= 5 || (ctx->prep_count % 120) == 0)
                plog("[FFX] Dispatch PREPARE_V2 fid=%llu reset=%d cmd=%p ren=%ux%u mvScale=(%.3f,%.3f) jit=(%.3f,%.3f) dt=%.2f near=%.3f far=%.1f dep=%p(%ux%u fmt=%u st=0x%x) mv=%p(%ux%u fmt=%u st=0x%x)",
                     (unsigned long long)p->frameID, (int)p->reset, p->commandList, p->renderSize.width, p->renderSize.height,
                     p->motionVectorScale.x, p->motionVectorScale.y, p->jitterOffset.x, p->jitterOffset.y,
                     p->frameTimeDelta, p->cameraNear, p->cameraFar,
                     p->depth.resource, p->depth.description.width, p->depth.description.height, p->depth.description.format, p->depth.state,
                     p->motionVectors.resource, p->motionVectors.description.width, p->motionVectors.description.height, p->motionVectors.description.format, p->motionVectors.state);
            if (ctx && ctx->fg_enabled && p->commandList)
                tb_emit_prepare(ctx, (ID3D12GraphicsCommandList*)p->commandList,
                                &p->depth, &p->motionVectors, p->renderSize, p->motionVectorScale, p->reset);
            break;
        }
        case FFX_DISPATCH_FG: {
            auto* d = reinterpret_cast<const ffxDispatchDescFrameGeneration*>(h);
            if (ctx) ctx->fg_disp_count++;
            if (!ctx || ctx->fg_disp_count <= 5 || (ctx->fg_disp_count % 120) == 0)
                plog("[FFX] Dispatch FG fid=%llu numGen=%u reset=%d cmd=%p presCol=%p(%ux%u fmt=%u) out0=%p(%ux%u fmt=%u)",
                     (unsigned long long)d->frameID, d->numGeneratedFrames, (int)d->reset, d->commandList,
                     d->presentColor.resource, d->presentColor.description.width, d->presentColor.description.height, d->presentColor.description.format,
                     d->outputs[0].resource, d->outputs[0].description.width, d->outputs[0].description.height, d->outputs[0].description.format);
            break;
        }
        case FFX_DISPATCH_FGSC_WAIT_DX12:
            break;
        default:
            plog("[FFX] Dispatch UNKNOWN type=0x%llx", (unsigned long long)h->type);
            break;
        }
    }
    return FFX_API_RETURN_OK;
}

} /* extern "C" */

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID /*reserved*/) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hinst);
        InitializeCriticalSection(&g_log_cs);
        InitializeCriticalSection(&g_tb_cs);
        plog("=== ChromaOS PRISM FFX FG shim attached (Track B) ===");
    } else if (reason == DLL_PROCESS_DETACH) {
        if (g_log) { fclose(g_log); g_log = NULL; }
        DeleteCriticalSection(&g_tb_cs);
        DeleteCriticalSection(&g_log_cs);
    }
    return TRUE;
}
