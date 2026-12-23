import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    visible: true
    width: 920
    height: 680
    title: "ChromaOS Setup"
    color: "#EEF2F7"

    property int step: 0
    property string lang: backend.lang
    property string selectedDe: "kde"
    property bool kbdOpen: false
    property var activeField: null
    property bool kbdShift: false
    property bool kbdSym: false

    readonly property var stringsZh: ({
        steps: ["欢迎", "网络", "账户", "桌面", "安装"],
        wTitle: "你好，欢迎使用 ChromaOS",
        wSub: "选择系统语言与所在时区，轻触继续开始。",
        tz: "所在时区",
        nTitle: "连接无线网络",
        nSub: "连接 Wi-Fi 并选择下载镜像源，稍后在线安装所选桌面。",
        scan: "重新扫描",
        pwPh: "点击输入 Wi-Fi 密码",
        conn: "加入网络",
        mirror: "软件下载镜像源",
        aTitle: "创建个人账户",
        aSub: "设置默认登录账号与局域网设备名。",
        user: "用户名",
        pass: "登录密码",
        host: "设备名称",
        auto: "开机自动登录桌面（推荐平板/掌机开启）",
        dTitle: "选择桌面环境",
        dSub: "按需在线下载并配置你喜欢的桌面形态：",
        kdeT: "KDE Plasma 6", kdeTag: "推荐", kdeD: "触控与桌面生产力兼备，含系统信息与硬件加速（约 900 MiB）",
        gnmT: "GNOME", gnmTag: "手势交互", gnmD: "简洁现代的全屏概览与平板手势体验（约 750 MiB）",
        denialT: "Denial Mobile", denialTag: "触控移动端", denialD: "Rust + Flutter 驱动的现代平板触控壳，外接显示器自动切桌面模式（约 450 MiB）",
        minT: "极简命令行模式", minTag: "0 MiB", minD: "仅保留基础系统与 SSH，不下载图形桌面",
        gaming: "附加 Gaming 游戏增强套件（Gamescope · MangoHud · Waydroid · FEX-Emu）",
        fcitx: "安装中文拼音输入法（Fcitx5）",
        iTitle: "正在为你安装 ChromaOS",
        iSub: "正在配置系统并下载桌面环境，请勿断电。",
        iDone: "全部安装与配置完成！可直接进入新桌面或重启系统。",
        back: "返回", next: "继续", start: "开始安装", enterDesktop: "立即进入桌面", reboot: "重启系统",
        online: "已连接", offline: "未连接网络"
    })
    readonly property var stringsEn: ({
        steps: ["Welcome", "Network", "Account", "Desktop", "Install"],
        wTitle: "Hello, welcome to ChromaOS",
        wSub: "Choose your language and timezone to begin setup.",
        tz: "Timezone",
        nTitle: "Connect to Wi-Fi",
        nSub: "Connect to a network and choose your package mirror.",
        scan: "Rescan",
        pwPh: "Tap to enter Wi-Fi passphrase",
        conn: "Connect",
        mirror: "Download Mirror",
        aTitle: "Create Your Account",
        aSub: "Set login credentials and device hostname.",
        user: "Username",
        pass: "Password",
        host: "Device Hostname",
        auto: "Sign in automatically on startup",
        dTitle: "Choose Your Desktop",
        dSub: "Your selected environment will be downloaded and configured:",
        kdeT: "KDE Plasma 6", kdeTag: "Recommended", kdeD: "Full tablet & desktop experience with Info Center (~900 MiB)",
        gnmT: "GNOME", gnmTag: "Touch Gestures", gnmD: "Clean gesture-driven workspace (~750 MiB)",
        denialT: "Denial Mobile", denialTag: "Touch Shell", denialD: "Rust + Flutter touch-first tablet shell with convergent external monitor mode (~450 MiB)",
        minT: "Minimal Console / SSH", minTag: "0 MiB", minD: "Core base system & SSH only, zero extra download",
        gaming: "Add Gaming Suite (Gamescope · MangoHud · Waydroid · FEX-Emu)",
        fcitx: "Add Chinese Pinyin Input Method (Fcitx5)",
        iTitle: "Installing ChromaOS",
        iSub: "Applying system settings and installing packages...",
        iDone: "Everything is ready. Enter your desktop now or restart.",
        back: "Back", next: "Continue", start: "Install Now", enterDesktop: "Enter Desktop", reboot: "Restart",
        online: "Connected", offline: "Not connected"
    })
    function t(k) { return (lang === "zh" ? stringsZh : stringsEn)[k] }

    function openKbd(field) {
        activeField = field
        kbdOpen = true
    }

    function goToStep(nextStep) {
        if (nextStep < 0 || nextStep > 4) return
        kbdOpen = false
        step = nextStep
        swipe.currentIndex = nextStep
        if (step === 1 && wifiModel.count === 0) backend.scanWifi()
    }

    component LightField: TextField {
        property bool maskInput: false
        echoMode: maskInput ? TextInput.Password : TextInput.Normal
        color: "#0F172A"
        placeholderTextColor: "#94A3B8"
        font.pixelSize: 14
        padding: 11
        background: Rectangle {
            radius: 11
            color: parent.activeFocus ? "#FFFFFF" : "#F8FAFC"
            border.width: parent.activeFocus ? 2 : 1.5
            border.color: parent.activeFocus ? "#2563EB" : "#E2E8F0"
            Behavior on border.color { ColorAnimation { duration: 120 } }
        }
        onActiveFocusChanged: if (activeFocus) win.openKbd(this)
    }

    component LightBtn: Button {
        property bool primary: false
        implicitHeight: 40
        leftPadding: 20; rightPadding: 20
        contentItem: Text {
            text: parent.text
            font.pixelSize: 14
            font.weight: Font.DemiBold
            color: !parent.enabled ? "#94A3B8" : (parent.primary ? "#FFFFFF" : "#1E293B")
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 11
            color: !parent.enabled ? "#F1F5F9"
                 : parent.primary ? (parent.pressed ? "#1E40AF" : (parent.hovered ? "#1D4ED8" : "#2563EB"))
                 : (parent.pressed ? "#E2E8F0" : (parent.hovered ? "#F8FAFC" : "#FFFFFF"))
            border.width: parent.primary ? 0 : 1
            border.color: "#CBD5E1"
            scale: parent.pressed ? 0.97 : 1.0
            Behavior on scale { NumberAnimation { duration: 80; easing.type: Easing.OutCubic } }
            Behavior on color { ColorAnimation { duration: 110 } }
        }
    }

    component CardOption: Rectangle {
        property string titleText: ""
        property string subText: ""
        property string tagText: ""
        property bool selected: false
        signal tapped()

        Layout.fillWidth: true
        implicitHeight: col.implicitHeight + 22
        radius: 14
        color: selected ? "#EFF6FF" : (ma.containsMouse ? "#F1F5F9" : "#FAFBFC")
        border.width: selected ? 2 : 1.5
        border.color: selected ? "#2563EB" : "#E2E8F0"
        scale: ma.pressed ? 0.985 : 1.0

        Behavior on color { ColorAnimation { duration: 130 } }
        Behavior on border.color { ColorAnimation { duration: 130 } }
        Behavior on scale { NumberAnimation { duration: 90; easing.type: Easing.OutCubic } }

        RowLayout {
            anchors.fill: parent
            anchors.margins: 14
            spacing: 12
            ColumnLayout {
                id: col
                Layout.fillWidth: true
                spacing: 3
                RowLayout {
                    spacing: 8
                    Text {
                        text: titleText
                        font.pixelSize: 15
                        font.weight: Font.DemiBold
                        color: "#0F172A"
                    }
                    Rectangle {
                        visible: tagText.length > 0
                        radius: 9
                        color: "#E0E7FF"
                        implicitWidth: tagLbl.implicitWidth + 14
                        implicitHeight: 20
                        Text {
                            id: tagLbl
                            anchors.centerIn: parent
                            text: tagText
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                            color: "#1D4ED8"
                        }
                    }
                }
                Text {
                    visible: subText.length > 0
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: subText
                    font.pixelSize: 13
                    color: "#64748B"
                }
            }
            Text {
                text: selected ? "✓" : "○"
                font.pixelSize: 17
                font.weight: Font.Bold
                color: selected ? "#2563EB" : "#CBD5E1"
            }
        }
        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: parent.tapped()
        }
    }

    Rectangle {
        id: sheet
        anchors.centerIn: parent
        width: Math.min(parent.width - 56, 780)
        height: Math.min(parent.height - 32, 720)
        radius: 22
        color: "#FFFFFF"
        border.width: 1
        border.color: "#D8E0EC"
        clip: true

        ColumnLayout {
            anchors.fill: parent
            spacing: 0

            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 30
                spacing: 16

                // Header
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    Image {
                        source: backend.logoUrl
                        visible: backend.logoUrl.length > 0
                        sourceSize: Qt.size(34, 34)
                        Layout.preferredWidth: 34; Layout.preferredHeight: 34
                        fillMode: Image.PreserveAspectFit
                    }
                    Text {
                        text: "ChromaOS"
                        font.pixelSize: 17
                        font.weight: Font.Bold
                        color: "#0F172A"
                    }
                    Item { Layout.fillWidth: true }
                    Repeater {
                        model: 5
                        Rectangle {
                            required property int index
                            radius: 11
                            implicitWidth: stepLbl.implicitWidth + 16
                            implicitHeight: 25
                            color: index === win.step ? "#EFF6FF" : "transparent"
                            Behavior on color { ColorAnimation { duration: 150 } }
                            Text {
                                id: stepLbl
                                anchors.centerIn: parent
                                text: t("steps")[index]
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                color: index < win.step ? "#10B981" : (index === win.step ? "#2563EB" : "#94A3B8")
                            }
                        }
                    }
                }

                // Native GPU-accelerated horizontal swipe view (144 FPS!)
                SwipeView {
                    id: swipe
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    interactive: false
                    clip: true

                    // Page 0: Welcome
                    ColumnLayout {
                        spacing: 14
                        Image {
                            source: backend.logoUrl
                            visible: backend.logoUrl.length > 0
                            sourceSize: Qt.size(72, 72)
                            Layout.preferredWidth: 72; Layout.preferredHeight: 72
                            fillMode: Image.PreserveAspectFit
                        }
                        Text { text: t("wTitle"); font.pixelSize: 24; font.weight: Font.Bold; color: "#0F172A" }
                        Text { text: t("wSub"); font.pixelSize: 14; color: "#64748B"; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 12
                            CardOption {
                                titleText: "简体中文"; subText: "zh_CN.UTF-8"; tagText: "默认"
                                selected: win.lang === "zh"
                                onTapped: { win.lang = "zh"; backend.lang = "zh"; fcitxChk.checked = true }
                            }
                            CardOption {
                                titleText: "English"; subText: "en_US.UTF-8"; tagText: ""
                                selected: win.lang === "en"
                                onTapped: { win.lang = "en"; backend.lang = "en"; fcitxChk.checked = false }
                            }
                        }
                        Text { text: t("tz"); font.pixelSize: 13; font.weight: Font.DemiBold; color: "#475569" }
                        ComboBox {
                            id: tzCombo
                            Layout.fillWidth: true
                            model: ["Asia/Shanghai","Asia/Tokyo","Asia/Singapore","UTC","America/Los_Angeles","America/New_York","Europe/London"]
                        }
                        Item { Layout.fillHeight: true }
                    }

                    // Page 1: Network & Mirror
                    ColumnLayout {
                        spacing: 10
                        Text { text: t("nTitle"); font.pixelSize: 23; font.weight: Font.Bold; color: "#0F172A" }
                        Text { text: t("nSub"); font.pixelSize: 13; color: "#64748B"; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        RowLayout {
                            Layout.fillWidth: true
                            Text {
                                text: backend.netOnline ? ("● " + t("online") + ": " + backend.netDesc) : ("● " + t("offline"))
                                color: backend.netOnline ? "#059669" : "#DC2626"
                                font.pixelSize: 13; font.weight: Font.DemiBold
                            }
                            Item { Layout.fillWidth: true }
                            LightBtn { text: t("scan"); implicitHeight: 34; onClicked: backend.scanWifi() }
                        }
                        ListView {
                            id: wifiList
                            Layout.fillWidth: true; Layout.fillHeight: true
                            clip: true; spacing: 4
                            model: wifiModel
                            delegate: Rectangle {
                                required property int index
                                required property string ssid
                                required property string signal
                                required property string security
                                required property bool inUse
                                width: wifiList.width; height: 40; radius: 9
                                color: wifiList.currentIndex === index ? "#EFF6FF" : "#F8FAFC"
                                border.width: wifiList.currentIndex === index ? 1.5 : 1
                                border.color: wifiList.currentIndex === index ? "#2563EB" : "#E2E8F0"
                                RowLayout {
                                    anchors.fill: parent; anchors.margins: 10
                                    Text { text: (inUse ? "✓  " : "") + ssid; font.pixelSize: 14; color: "#0F172A"; font.weight: Font.Medium }
                                    Item { Layout.fillWidth: true }
                                    Text { text: signal + "% · " + (security || "Open"); font.pixelSize: 12; color: "#64748B" }
                                }
                                MouseArea { anchors.fill: parent; onClicked: wifiList.currentIndex = index }
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            LightField {
                                id: wifiPwField; Layout.fillWidth: true; maskInput: true
                                placeholderText: t("pwPh")
                            }
                            LightBtn {
                                text: t("conn")
                                onClicked: {
                                    if (wifiList.currentIndex >= 0) {
                                        win.kbdOpen = false
                                        backend.connectWifi(wifiModel.get(wifiList.currentIndex).ssid, wifiPwField.text)
                                    }
                                }
                            }
                        }
                        Text { text: t("mirror"); font.pixelSize: 13; font.weight: Font.DemiBold; color: "#475569" }
                        ComboBox {
                            id: mirrorCombo
                            Layout.fillWidth: true
                            textRole: "label"; valueRole: "url"
                            model: [
                                { label: "Aliyun Direct (阿里云直连)", url: "https://mirrors.aliyun.com/fedora" },
                                { label: "Tsinghua TUNA (清华大学)", url: "https://mirrors.tuna.tsinghua.edu.cn/fedora" },
                                { label: "Nanjing Univ NJU (南京大学)", url: "https://mirrors.nju.edu.cn/fedora" },
                                { label: "Fedora Official (官方源)", url: "" }
                            ]
                        }
                    }

                    // Page 2: Account
                    ColumnLayout {
                        spacing: 10
                        Text { text: t("aTitle"); font.pixelSize: 23; font.weight: Font.Bold; color: "#0F172A" }
                        Text { text: t("aSub"); font.pixelSize: 13; color: "#64748B" }
                        Text { text: t("user"); font.pixelSize: 13; font.weight: Font.DemiBold; color: "#475569" }
                        LightField { id: userField; Layout.fillWidth: true; text: "chroma" }
                        Text { text: t("pass"); font.pixelSize: 13; font.weight: Font.DemiBold; color: "#475569" }
                        LightField { id: passField; Layout.fillWidth: true; text: "chromaos"; maskInput: true }
                        Text { text: t("host"); font.pixelSize: 13; font.weight: Font.DemiBold; color: "#475569" }
                        LightField { id: hostField; Layout.fillWidth: true; text: backend.defaultHostname }
                        CheckBox { id: autoLoginChk; text: t("auto"); checked: true }
                        Text { id: acctErr; visible: false; color: "#DC2626"; font.pixelSize: 13 }
                        Item { Layout.fillHeight: true }
                    }

                    // Page 3: Desktop
                    ColumnLayout {
                        spacing: 10
                        Text { text: t("dTitle"); font.pixelSize: 23; font.weight: Font.Bold; color: "#0F172A" }
                        Text { text: t("dSub"); font.pixelSize: 13; color: "#64748B" }
                        ScrollView {
                            id: desktopScroll
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                            ColumnLayout {
                                width: desktopScroll.availableWidth - 6
                                spacing: 8
                                CardOption {
                                    titleText: t("kdeT"); subText: t("kdeD"); tagText: t("kdeTag")
                                    selected: win.selectedDe === "kde"; onTapped: win.selectedDe = "kde"
                                }
                                CardOption {
                                    titleText: t("gnmT"); subText: t("gnmD"); tagText: t("gnmTag")
                                    selected: win.selectedDe === "gnome"; onTapped: win.selectedDe = "gnome"
                                }
                                CardOption {
                                    titleText: t("denialT"); subText: t("denialD"); tagText: t("denialTag")
                                    selected: win.selectedDe === "denial-mobile"; onTapped: win.selectedDe = "denial-mobile"
                                }
                                CardOption {
                                    titleText: t("minT"); subText: t("minD"); tagText: t("minTag")
                                    selected: win.selectedDe === "minimal"; onTapped: win.selectedDe = "minimal"
                                }
                                CheckBox { id: gamingChk; text: t("gaming"); checked: false }
                                CheckBox { id: fcitxChk; text: t("fcitx"); checked: win.lang === "zh" }
                            }
                        }
                        Text { id: errBanner; visible: false; color: "#DC2626"; font.pixelSize: 13 }
                    }

                    // Page 4: Installing
                    ColumnLayout {
                        spacing: 14
                        Text { text: t("iTitle"); font.pixelSize: 23; font.weight: Font.Bold; color: "#0F172A" }
                        Text { text: backend.installDone ? t("iDone") : t("iSub"); font.pixelSize: 14; color: "#64748B" }
                        Rectangle {
                            Layout.fillWidth: true; height: 10; radius: 5; color: "#E2E8F0"
                            Rectangle {
                                height: parent.height; radius: 5; color: "#2563EB"
                                width: parent.width * (backend.installProgress / 100.0)
                                Behavior on width { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
                            }
                        }
                        ScrollView {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            background: Rectangle { radius: 11; color: "#F8FAFC"; border.width: 1; border.color: "#E2E8F0" }
                            TextArea {
                                readOnly: true; text: backend.installLog
                                font.family: "monospace"; font.pixelSize: 12; color: "#334155"
                                background: null
                            }
                        }
                        RowLayout {
                            visible: backend.installDone
                            spacing: 10
                            LightBtn {
                                primary: true
                                visible: win.selectedDe !== "minimal"
                                text: t("enterDesktop")
                                onClicked: backend.enterDesktopNow()
                            }
                            LightBtn {
                                primary: win.selectedDe === "minimal"
                                text: t("reboot")
                                onClicked: backend.rebootNow()
                            }
                        }
                    }
                }

                // Footer buttons
                RowLayout {
                    Layout.fillWidth: true
                    LightBtn {
                        text: t("back")
                        visible: win.step < 4
                        enabled: win.step > 0
                        onClicked: goToStep(win.step - 1)
                    }
                    Item { Layout.fillWidth: true }
                    LightBtn {
                        primary: true
                        visible: win.step < 4
                        text: win.step === 3 ? t("start") : t("next")
                        onClicked: {
                            if (win.step === 2) {
                                if (!backend.validateAccount(userField.text, passField.text)) {
                                    acctErr.text = (win.lang === "zh")
                                        ? "用户名需小写字母开头，且密码不能为空。"
                                        : "Valid lowercase username & non-empty password required."
                                    acctErr.visible = true
                                    return
                                }
                                acctErr.visible = false
                            }
                            if (win.step === 3) {
                                if (win.selectedDe !== "minimal" && !backend.netOnline) {
                                    errBanner.text = (win.lang === "zh")
                                        ? "安装 KDE / GNOME / Denial Mobile 需要先连接网络，或改选极简模式。"
                                        : "Network required for KDE/GNOME/Denial Mobile, or select Minimal."
                                    errBanner.visible = true
                                    return
                                }
                                errBanner.visible = false
                                goToStep(4)
                                backend.startInstall(
                                    win.lang === "zh" ? "zh_CN.UTF-8" : "en_US.UTF-8",
                                    tzCombo.currentText,
                                    userField.text,
                                    passField.text,
                                    hostField.text,
                                    autoLoginChk.checked,
                                    win.selectedDe,
                                    gamingChk.checked,
                                    fcitxChk.checked,
                                    mirrorCombo.currentValue
                                )
                                return
                            }
                            goToStep(win.step + 1)
                        }
                    }
                }
            }

            // Smooth GPU-animated Touch Keyboard drawer
            Rectangle {
                id: kbdTray
                Layout.fillWidth: true
                Layout.preferredHeight: win.kbdOpen ? 192 : 0
                color: "#E8ECF2"
                clip: true
                Behavior on Layout.preferredHeight {
                    NumberAnimation { duration: 170; easing.type: Easing.OutExpo }
                }
                Rectangle { anchors.top: parent.top; width: parent.width; height: 1; color: "#D5DCE6" }
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 5
                    readonly property var rowsLower: [
                        ["1","2","3","4","5","6","7","8","9","0"],
                        ["q","w","e","r","t","y","u","i","o","p"],
                        ["a","s","d","f","g","h","j","k","l"],
                        ["SHIFT","z","x","c","v","b","n","m","BS"]
                    ]
                    readonly property var rowsSym: [
                        ["!","@","#","$","%","^","&","*","(",")"],
                        ["-","_","=","+","[","]","{","}","\\","|"],
                        [";",":","'","\"",",",".","<",">","/","?"],
                        ["ABC","~","`","BS"]
                    ]
                    Repeater {
                        model: win.kbdSym ? parent.rowsSym : parent.rowsLower
                        RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 5
                            Repeater {
                                model: modelData
                                Button {
                                    required property string modelData
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: 33
                                    focusPolicy: Qt.NoFocus
                                    property bool isSp: (modelData === "SHIFT" || modelData === "BS" || modelData === "ABC")
                                    text: modelData === "SHIFT" ? "⇧" : (modelData === "BS" ? "⌫" : (modelData === "ABC" ? "ABC" : ((win.kbdShift && !win.kbdSym) ? modelData.toUpperCase() : modelData)))
                                    contentItem: Text {
                                        text: parent.text; font.pixelSize: 13; font.weight: Font.Medium
                                        color: "#0F172A"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                    }
                                    background: Rectangle {
                                        radius: 7
                                        color: parent.pressed ? "#DBEAFE" : (parent.isSp ? "#D4DCE7" : "#FFFFFF")
                                        border.width: parent.isSp ? 0 : 1; border.color: "#CED6E0"
                                    }
                                    onClicked: {
                                        if (modelData === "SHIFT") win.kbdShift = !win.kbdShift
                                        else if (modelData === "ABC") win.kbdSym = false
                                        else if (modelData === "BS") {
                                            if (win.activeField && win.activeField.text.length > 0)
                                                win.activeField.remove(win.activeField.cursorPosition - 1, win.activeField.cursorPosition)
                                        } else if (win.activeField) {
                                            win.activeField.insert(win.activeField.cursorPosition, text)
                                            if (win.kbdShift) win.kbdShift = false
                                        }
                                    }
                                }
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Button {
                            Layout.preferredHeight: 33; Layout.preferredWidth: 74; focusPolicy: Qt.NoFocus
                            text: win.kbdSym ? "ABC" : "?123"
                            background: Rectangle { radius: 7; color: "#D4DCE7" }
                            onClicked: win.kbdSym = !win.kbdSym
                        }
                        Button {
                            Layout.preferredHeight: 33; Layout.fillWidth: true; focusPolicy: Qt.NoFocus
                            text: "Space"
                            background: Rectangle { radius: 7; color: "#FFFFFF"; border.width: 1; border.color: "#CED6E0" }
                            onClicked: if (win.activeField) win.activeField.insert(win.activeField.cursorPosition, " ")
                        }
                        LightBtn {
                            primary: true; implicitHeight: 33; text: win.lang === "zh" ? "完成" : "Done"
                            focusPolicy: Qt.NoFocus
                            onClicked: { win.kbdOpen = false; if (win.activeField) win.activeField.focus = false }
                        }
                    }
                }
            }
        }
    }

    ListModel { id: wifiModel }

    Connections {
        target: backend
        function onWifiScanned(items) {
            wifiModel.clear()
            for (var i = 0; i < items.length; i++) wifiModel.append(items[i])
        }
    }
}
