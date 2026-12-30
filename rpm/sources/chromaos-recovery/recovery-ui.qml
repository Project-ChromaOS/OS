import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    visible: true
    width: 1080
    height: 700
    title: "Chroma Recovery"
    color: cBg

    property bool darkMode: false
    property string page: "home"
    property string kernelSourceMode: "online"
    property string kernelSourcePath: "/mnt/usb/kernel"
    property string kernelEntryMode: "replace_with_backup"
    property string selectedDesktop: "kde"
    property bool includeGaming: true
    property string selectedMirror: "tuna"
    property string storageMode: "loopback"
    property string toastText: ""
    property bool powerModalOpen: false

    // Porcelain Light (default) / Obsidian Dark tokens
    readonly property color cBg:        darkMode ? "#0B0D12" : "#F6F7F9"
    readonly property color cRail:      darkMode ? "#0E1117" : "#F1F3F6"
    readonly property color cSurface:   darkMode ? "#13161E" : "#FFFFFF"
    readonly property color cSubtle:    darkMode ? "#171B25" : "#F8FAFC"
    readonly property color cBorder:    darkMode ? "#232836" : "#E5E7EB"
    readonly property color cBorderStr: darkMode ? "#333B4F" : "#CBD5E1"
    readonly property color cInk:       darkMode ? "#F1F5F9" : "#0F172A"
    readonly property color cInk2:      darkMode ? "#A6B0C3" : "#475569"
    readonly property color cInk3:      darkMode ? "#7A869B" : "#64748B"
    readonly property color cAccent:    darkMode ? "#3B82F6" : "#2563EB"
    readonly property color cAccentBg:  darkMode ? "#18243A" : "#EFF6FF"
    readonly property color cOk:        darkMode ? "#10B981" : "#059669"
    readonly property color cOkBg:      darkMode ? "#0F261F" : "#ECFDF5"
    readonly property color cDanger:    darkMode ? "#EF4444" : "#DC2626"
    readonly property color cDangerBg:  darkMode ? "#2A1517" : "#FEF2F2"

    Connections {
        target: backend
        function onToastMessage(msg) {
            toastText = msg
            toastTimer.restart()
        }
    }

    Timer {
        id: toastTimer
        interval: 2800
        onTriggered: toastText = ""
    }

    component NavItem: Rectangle {
        property string key
        property string label
        readonly property bool active: win.page === key
        Layout.fillWidth: true
        height: 44
        radius: 10
        color: active ? cSurface : "transparent"
        border.width: active ? 1 : 0
        border.color: cBorder

        Text {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: 14
            text: parent.label
            font.pixelSize: 14
            font.weight: parent.active ? Font.DemiBold : Font.Normal
            color: parent.active ? cInk : cInk2
        }

        MouseArea {
            anchors.fill: parent
            onClicked: {
                win.page = parent.key
                if (parent.key === "entries") backend.refreshEntries()
            }
        }
    }

    component ActionCard: Rectangle {
        property string cardTitle
        property string cardDesc
        property string cardCta
        property bool accent: false
        signal clicked()

        radius: 14
        color: cSurface
        border.width: 1
        border.color: cBorder
        Layout.fillWidth: true
        implicitHeight: 152

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 20
            spacing: 8

            Text {
                text: parent.parent.cardTitle
                font.pixelSize: 16
                font.weight: Font.DemiBold
                color: cInk
            }
            Text {
                text: parent.parent.cardDesc
                font.pixelSize: 13
                color: cInk2
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
            Text {
                text: parent.parent.cardCta + "  →"
                font.pixelSize: 13
                font.weight: Font.Medium
                color: parent.parent.accent ? cAccent : cInk2
            }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: parent.clicked()
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Top 48px status bar
        Rectangle {
            Layout.fillWidth: true
            height: 48
            color: cSurface
            border.width: 0

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: cBorder
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 14
                spacing: 12

                Text {
                    text: "△  Chroma Recovery"
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                    color: cInk
                }
                Rectangle {
                    height: 24
                    width: metaLabel.implicitWidth + 16
                    radius: 6
                    color: cSubtle
                    border.width: 1
                    border.color: cBorder
                    Text {
                        id: metaLabel
                        anchors.centerIn: parent
                        text: backend.boardMeta
                        font.pixelSize: 12
                        color: cInk2
                    }
                }
                Item { Layout.fillWidth: true }

                Rectangle {
                    height: 30
                    width: themeLbl.implicitWidth + 20
                    radius: 8
                    color: cSubtle
                    border.width: 1
                    border.color: cBorder
                    Text {
                        id: themeLbl
                        anchors.centerIn: parent
                        text: win.darkMode ? "亮色" : "暗色"
                        font.pixelSize: 12
                        color: cInk2
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: win.darkMode = !win.darkMode
                    }
                }

                Rectangle {
                    height: 30
                    width: pwrLbl.implicitWidth + 22
                    radius: 8
                    color: cSubtle
                    border.width: 1
                    border.color: cBorder
                    Text {
                        id: pwrLbl
                        anchors.centerIn: parent
                        text: "电源"
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        color: cInk
                    }
                    MouseArea {
                        anchors.fill: parent
                        onClicked: win.powerModalOpen = true
                    }
                }
            }
        }

        // Body: left nav rail + main stage
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.fillHeight: true
                width: 210
                color: cRail

                Rectangle {
                    anchors.right: parent.right
                    height: parent.height
                    width: 1
                    color: cBorder
                }

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 12
                    spacing: 4

                    NavItem { key: "home"; label: "概览" }
                    NavItem { key: "kernel"; label: "更新内核" }
                    NavItem { key: "install"; label: "在线组装系统" }
                    NavItem { key: "entries"; label: "引导项管理" }
                    NavItem { key: "tools"; label: "网络与工具" }

                    Item { Layout.fillHeight: true }

                    Rectangle { Layout.fillWidth: true; height: 1; color: cBorder }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 8
                        spacing: 4
                        Text { text: "ESP: " + backend.espStatus; font.pixelSize: 12; color: cInk3; elide: Text.ElideMiddle; Layout.fillWidth: true }
                        Text { text: "运行模式: RAM SquashFS"; font.pixelSize: 12; color: cInk3 }
                    }
                }
            }

            // Main stage
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true

                // HOME
                ScrollView {
                    visible: win.page === "home"
                    anchors.fill: parent
                    anchors.margins: 28
                    clip: true

                    ColumnLayout {
                        width: win.width - 210 - 56
                        spacing: 20

                        ColumnLayout {
                            spacing: 6
                            Text { text: backend.boardName; font.pixelSize: 26; font.weight: Font.DemiBold; color: cInk }
                            Text { text: "独立内存恢复系统（RAM-resident）· 不依赖主系统即可更新内核、管理 Visor 引导项与在线重装 ChromaOS 45。"; font.pixelSize: 13; color: cInk2; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 44
                            radius: 10
                            color: cSurface
                            border.width: 1
                            border.color: cBorder
                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 16
                                anchors.rightMargin: 16
                                spacing: 20
                                Text { text: "●  ESP 已就绪：" + backend.espStatus; font.pixelSize: 12; color: cOk }
                                Text { text: "●  引导项：" + backend.entries.length + " 个"; font.pixelSize: 12; color: cInk2 }
                                Item { Layout.fillWidth: true }
                                Text { text: backend.busy ? backend.statusText : "就绪"; font.pixelSize: 12; color: cInk3 }
                            }
                        }

                        GridLayout {
                            columns: 2
                            columnSpacing: 16
                            rowSpacing: 16
                            Layout.fillWidth: true

                            ActionCard {
                                cardTitle: "一键更新内核"
                                cardDesc: "校验 ARM64 Image 与 DTB，自动备份旧内核并创建旧引导项，支持原地更新或新建独立版本引导项。"
                                cardCta: "打开内核更新"
                                accent: true
                                onClicked: win.page = "kernel"
                            }
                            ActionCard {
                                cardTitle: "在线组装 ChromaOS 45"
                                cardDesc: "在真机上直接调用 dnf5 --installroot 从国内镜像与官方源拉包组装，装完即最新。"
                                cardCta: "开始组装"
                                onClicked: win.page = "install"
                            }
                            ActionCard {
                                cardTitle: "Visor 引导项管理"
                                cardDesc: "查看、设为默认、一键备份或还原备份引导项；保护 Recovery 与原厂 Android 不被误删。"
                                cardCta: "管理引导项"
                                onClicked: { backend.refreshEntries(); win.page = "entries" }
                            }
                            ActionCard {
                                cardTitle: "网络与维护工具"
                                cardDesc: "Wi-Fi 配网、镜像测速、按需开启无线 SSH（随机 6 位 PIN）与导出诊断日志。"
                                cardCta: "打开工具"
                                onClicked: win.page = "tools"
                            }
                        }
                    }
                }

                // KERNEL UPDATE
                ScrollView {
                    visible: win.page === "kernel"
                    anchors.fill: parent
                    anchors.margins: 28
                    clip: true

                    ColumnLayout {
                        width: win.width - 210 - 56
                        spacing: 18

                        ColumnLayout {
                            spacing: 4
                            Text { text: "一键更新内核"; font.pixelSize: 22; font.weight: Font.DemiBold; color: cInk }
                            Text { text: "更新前会自动把当前 ESP 内核与引导配置备份为独立的 backup 引导项，失败或黑屏可随时在 Visor 菜单切回。"; font.pixelSize: 13; color: cInk2; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Button {
                                text: "在线最新 kernel-chromaos"
                                highlighted: win.kernelSourceMode === "online"
                                onClicked: win.kernelSourceMode = "online"
                            }
                            Button {
                                text: "本地目录 / U 盘"
                                highlighted: win.kernelSourceMode === "local_dir"
                                onClicked: win.kernelSourceMode = "local_dir"
                            }
                        }

                        TextField {
                            visible: win.kernelSourceMode === "local_dir"
                            Layout.fillWidth: true
                            text: win.kernelSourcePath
                            placeholderText: "/mnt/usb/kernel"
                            onTextChanged: win.kernelSourcePath = text
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Button {
                                text: "替换主项并自动备份旧引导项（推荐）"
                                highlighted: win.kernelEntryMode === "replace_with_backup"
                                onClicked: win.kernelEntryMode = "replace_with_backup"
                            }
                            Button {
                                text: "保留旧项并创建新版本引导项"
                                highlighted: win.kernelEntryMode === "create_new_entry"
                                onClicked: win.kernelEntryMode = "create_new_entry"
                            }
                        }

                        Button {
                            text: backend.busy ? ("执行中 " + backend.progress + "%") : "开始安全更新内核"
                            enabled: !backend.busy
                            highlighted: true
                            onClicked: backend.updateKernel(win.kernelSourceMode, win.kernelSourcePath, win.kernelEntryMode)
                        }

                        ProgressBar {
                            visible: backend.busy || backend.progress > 0
                            Layout.fillWidth: true
                            from: 0; to: 100
                            value: backend.progress
                        }

                        Rectangle {
                            visible: backend.logText.length > 0
                            Layout.fillWidth: true
                            implicitHeight: 150
                            radius: 10
                            color: cSubtle
                            border.width: 1
                            border.color: cBorder
                            ScrollView {
                                anchors.fill: parent
                                anchors.margins: 12
                                Text {
                                    text: backend.logText
                                    font.pixelSize: 12
                                    color: cInk2
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
                }

                // ONLINE OS INSTALL
                ScrollView {
                    visible: win.page === "install"
                    anchors.fill: parent
                    anchors.margins: 28
                    clip: true

                    ColumnLayout {
                        width: win.width - 210 - 56
                        spacing: 16

                        ColumnLayout {
                            spacing: 4
                            Text { text: "在线组装 ChromaOS 45"; font.pixelSize: 22; font.weight: Font.DemiBold; color: cInk }
                            Text { text: "直接通过 dnf5 --installroot 从清华/中科大 Fedora 镜像与官方源在线组装最新系统。"; font.pixelSize: 13; color: cInk2 }
                        }

                        RowLayout {
                            spacing: 10
                            Button { text: "KDE Plasma 6"; highlighted: win.selectedDesktop === "kde"; onClicked: win.selectedDesktop = "kde" }
                            Button { text: "GNOME"; highlighted: win.selectedDesktop === "gnome"; onClicked: win.selectedDesktop = "gnome" }
                            Button { text: "Denial Mobile"; highlighted: win.selectedDesktop === "denial-mobile"; onClicked: win.selectedDesktop = "denial-mobile" }
                        }

                        CheckBox {
                            text: "附加 Gaming 套件（Gamescope · MangoHud · Waydroid · FEX-Emu）"
                            checked: win.includeGaming
                            onToggled: win.includeGaming = checked
                        }

                        RowLayout {
                            spacing: 10
                            Button { text: "清华 TUNA"; highlighted: win.selectedMirror === "tuna"; onClicked: win.selectedMirror = "tuna" }
                            Button { text: "中科大 USTC"; highlighted: win.selectedMirror === "ustc"; onClicked: win.selectedMirror = "ustc" }
                            Button { text: "Loopback"; highlighted: win.storageMode === "loopback"; onClicked: win.storageMode = "loopback" }
                            Button { text: "独立分区"; highlighted: win.storageMode === "raw"; onClicked: win.storageMode = "raw" }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            TextField { id: userField; text: "chroma"; placeholderText: "用户名"; Layout.fillWidth: true }
                            TextField { id: passField; text: "chromaos"; placeholderText: "密码"; echoMode: TextInput.Password; Layout.fillWidth: true }
                        }

                        Button {
                            text: backend.busy ? ("组装中 " + backend.progress + "%") : "开始在线组装并更新引导项"
                            enabled: !backend.busy
                            highlighted: true
                            onClicked: backend.installOsOnline(win.selectedDesktop, win.includeGaming, win.selectedMirror, win.storageMode, userField.text, passField.text)
                        }

                        ProgressBar {
                            visible: backend.busy || backend.progress > 0
                            Layout.fillWidth: true
                            from: 0; to: 100
                            value: backend.progress
                        }

                        Text { text: backend.statusText; font.pixelSize: 12; color: cInk2 }
                    }
                }

                // BOOT ENTRIES
                ScrollView {
                    visible: win.page === "entries"
                    anchors.fill: parent
                    anchors.margins: 28
                    clip: true

                    ColumnLayout {
                        width: win.width - 210 - 56
                        spacing: 16

                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout {
                                spacing: 4
                                Text { text: "Visor 引导项管理"; font.pixelSize: 22; font.weight: Font.DemiBold; color: cInk }
                                Text { text: "Chroma Recovery 与原厂 Android 引导项受保护，不可删除。"; font.pixelSize: 13; color: cInk2 }
                            }
                            Item { Layout.fillWidth: true }
                            Button { text: "刷新"; onClicked: backend.refreshEntries() }
                        }

                        Repeater {
                            model: backend.entries
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                implicitHeight: 82
                                radius: 12
                                color: cSurface
                                border.width: modelData.is_default ? 2 : 1
                                border.color: modelData.is_default ? cAccent : cBorder

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 16
                                    spacing: 12

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 3
                                        Text { text: modelData.title + (modelData.is_default ? "  [默认]" : "") + (modelData.protected ? "  [受保护]" : ""); font.pixelSize: 14; font.weight: Font.DemiBold; color: cInk }
                                        Text { text: modelData.filename + "  ·  " + modelData.linux; font.pixelSize: 12; color: cInk3 }
                                    }

                                    Button { text: "设为默认"; enabled: !modelData.is_default; onClicked: backend.setDefaultEntry(modelData.filename) }
                                    Button { text: "备份"; onClicked: backend.backupEntry(modelData.filename) }
                                    Button { text: "删除"; enabled: !modelData.protected; onClicked: backend.deleteEntry(modelData.filename) }
                                }
                            }
                        }
                    }
                }

                // NETWORK & TOOLS
                ScrollView {
                    visible: win.page === "tools"
                    anchors.fill: parent
                    anchors.margins: 28
                    clip: true

                    ColumnLayout {
                        width: win.width - 210 - 56
                        spacing: 16

                        Text { text: "网络与维护工具"; font.pixelSize: 22; font.weight: Font.DemiBold; color: cInk }

                        RowLayout {
                            spacing: 10
                            Button { text: "扫描 Wi-Fi"; enabled: !backend.busy; onClicked: backend.scanWifi() }
                            Button { text: "测速镜像源"; enabled: !backend.busy; onClicked: backend.testMirrors() }
                            Button { text: "导出诊断日志"; enabled: !backend.busy; onClicked: backend.exportLogs() }
                            Button {
                                text: backend.sshEnabled ? ("关闭 SSH (PIN " + backend.sshPin + ")") : "开启无线 SSH"
                                onClicked: backend.setSsh(!backend.sshEnabled)
                            }
                        }

                        Repeater {
                            model: backend.wifiList
                            delegate: Rectangle {
                                Layout.fillWidth: true
                                height: 48
                                radius: 10
                                color: cSurface
                                border.width: 1
                                border.color: cBorder
                                RowLayout {
                                    anchors.fill: parent
                                    anchors.margins: 12
                                    Text { text: modelData.ssid + (modelData.active ? "  (已连接)" : ""); font.pixelSize: 13; color: cInk; Layout.fillWidth: true }
                                    Text { text: modelData.signal + "%"; font.pixelSize: 12; color: cInk3 }
                                    Button { text: "连接"; onClicked: backend.connectWifi(modelData.ssid, "") }
                                }
                            }
                        }
                    }
                }

                // Toast
                Rectangle {
                    visible: win.toastText.length > 0
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottomMargin: 18
                    height: 36
                    width: toastLbl.implicitWidth + 32
                    radius: 18
                    color: cInk
                    Text {
                        id: toastLbl
                        anchors.centerIn: parent
                        text: win.toastText
                        font.pixelSize: 12
                        color: cSurface
                    }
                }
            }
        }
    }

    // Power modal
    Rectangle {
        visible: win.powerModalOpen
        anchors.fill: parent
        color: "#66000000"

        Rectangle {
            anchors.centerIn: parent
            width: 360
            implicitHeight: 240
            radius: 16
            color: cSurface
            border.width: 1
            border.color: cBorder

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 22
                spacing: 10
                Text { text: "电源与启动"; font.pixelSize: 16; font.weight: Font.DemiBold; color: cInk }
                Button { Layout.fillWidth: true; text: "重启系统"; highlighted: true; onClicked: backend.powerAction("reboot") }
                Button { Layout.fillWidth: true; text: "重启至 Fastboot"; onClicked: backend.powerAction("fastboot") }
                Button { Layout.fillWidth: true; text: "关机"; onClicked: backend.powerAction("poweroff") }
                Button { Layout.fillWidth: true; text: "取消"; onClicked: win.powerModalOpen = false }
            }
        }
    }
}
