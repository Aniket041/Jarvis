import QtQuick
import QtQuick.Controls
import QtQuick.Window

ApplicationWindow {
    id: win
    visible: true
    title: "JARVIS · Assistant"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
    color: "transparent"
    font.family: "Segoe UI"
    property var ui: assistant ? assistant.state : ({mode:'off', voice:'off', messages:[], steps:[], seconds:-1})
    readonly property bool panel: ui.mode === "panel"
    readonly property bool pill: ui.mode === "pill"
    readonly property bool orbOnly: ui.mode === "orb"
    readonly property bool voice: ui.voice !== "off"
    readonly property bool turn: voice && ui.voice !== "waiting"
    readonly property bool idle: !ui.busy && !ui.task && !turn && !ui.messages.length
    readonly property string status: {
        if (ui.seconds >= 0) return "PC shutdown in " + ui.seconds + "s"
        if (ui.stopping) return "Stopping…"
        if (ui.paused) return "Report paused"
        if (ui.task === "report") return ui.busy ? "Preparing your report" : "Review your report"
        if (ui.busy) return "Thinking…"
        if (ui.task) return "Review this action"
        return ({loading:"Preparing voice…",waking:"Getting ready…",waiting:"Waiting for Jarvis",
            listening:"Listening…",recognizing:"Recognizing…",thinking:"Thinking…",
            speaking:"Speaking…",muting:"Turning microphone off…"})[ui.voice] ||
            (idle ? "How can I help?" : "Ready")
    }
    property real level: 0
    property int rightEdge: Screen.desktopAvailableWidth - 24
    property int bottomEdge: Screen.desktopAvailableHeight - 22
    property bool animating: false
    width: panel ? Math.min(420,Screen.desktopAvailableWidth-12) : pill ? 354 : 104
    height: panel ? Math.min(566,Screen.desktopAvailableHeight-12) : pill ? 132 : 104
    x: Math.max(0, rightEdge-width)
    y: Math.max(0, bottomEdge-height)
    Behavior on width { enabled: win.animating; NumberAnimation { duration: 230; easing.type:Easing.OutCubic } }
    Behavior on height { enabled: win.animating; NumberAnimation { duration: 230; easing.type:Easing.OutCubic } }
    Component.onCompleted: { animating = true; if (panel) input.forceActiveFocus() }
    onPanelChanged: if(panel) input.forceActiveFocus()
    onClosing: function(event) {event.accepted = false; assistant.close()}
    function expand() { assistant.showMode("panel"); win.raise(); win.requestActivate(); input.forceActiveFocus() }
    function toggleVoice() { if (voice) assistant.mute(); else assistant.listen(true) }
    function send() { if (assistant.send(input.text)) input.clear() }
    Shortcut { sequence: "Escape"; onActivated: if (turn) assistant.mute(); else assistant.showMode("orb") }
    Connections {
        target: assistant
        function onVolume(v) { win.level = v }
        function onReveal() { win.expand() }
    }
    Behavior on level { NumberAnimation {duration:95} }

    component Handle: MouseArea {
        property real lastX
        property real lastY
        property bool moved
        cursorShape: Qt.SizeAllCursor
        onPressed: function(m) {
            let point = mapToGlobal(m.x,m.y)
            lastX = point.x; lastY = point.y; moved = false
        }
        onPositionChanged: function(m) {
            if (!pressed) return
            let point = mapToGlobal(m.x,m.y)
            let dx = point.x-lastX, dy = point.y-lastY
            if(!moved && Math.abs(dx)+Math.abs(dy)<4) return
            moved = true
            win.rightEdge = Math.max(win.width,Math.min(Screen.desktopAvailableWidth,win.rightEdge+dx))
            win.bottomEdge = Math.max(win.height,Math.min(Screen.desktopAvailableHeight,win.bottomEdge+dy))
            lastX = point.x; lastY = point.y
        }
    }

    Orb {
        anchors.fill: parent
        visible: win.orbOnly
        running: win.visible
        Handle {
            anchors.fill: parent
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: function(m) {
                if (moved) return
                if (m.button === Qt.RightButton) win.toggleVoice()
                else win.expand()
            }
            hoverEnabled: true
            ToolTip.visible: containsMouse
            ToolTip.text: win.voice ? "Wake listening on · Right-click to mute" : "Open JARVIS · Right-click to speak"
        }
        Rectangle {
            anchors { right:parent.right; bottom:parent.bottom; margins:17 }
            width: 11; height: width; radius: width/2
            color: win.voice ? "#53e4af" : "#a199b4"
            border.width: 2; border.color: "#251c36"
        }
    }

    Item {
        anchors.fill: parent
        visible: win.pill
        opacity: win.width >= 315 && win.height >= 126 ? 1 : 0
        Behavior on opacity {NumberAnimation {duration:120}}
        Rectangle {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: capsule.top; bottomMargin:7 }
            width: caption.width+26; height:34; radius:17
            color:"#df20192f"
            Text { id:caption; anchors.centerIn:parent; text:win.status; color:"#f8f3ff"; font.pixelSize:15 }
        }
        Rectangle {
            id:capsule
            anchors { horizontalCenter:parent.horizontalCenter; bottom:parent.bottom; bottomMargin:9 }
            width: 334; height:70; radius:35
            gradient: Gradient {
                GradientStop {position:0;color:"#f544355f"}
                GradientStop {position:1;color:"#f4161427"}
            }
            border.color:"#907f6d9e"
            Handle {anchors.fill:parent; onClicked: if(!moved)win.expand()}
            Orb { width:68; height:68; x:4; anchors.verticalCenter:parent.verticalCenter; active:true; energy:win.level }
            Row {
                id:wave
                x:78; height:40; spacing:3
                anchors.verticalCenter:parent.verticalCenter
                property var levels: new Array(25).fill(0)
                Timer {
                    interval:65; repeat:true; running:win.pill
                    onTriggered: wave.levels = wave.levels.slice(1).concat([win.ui.voice === "listening" ? win.level : 0])
                }
                Repeater {
                    model:25
                    Rectangle {
                        required property int index
                        width:3; radius:1.5
                        height:4 + Math.min(34,wave.levels[index]*36) + Math.abs(Math.sin(index*1.8))*3
                        anchors.verticalCenter:parent.verticalCenter
                        color:index%3===0 ? "#efc2ff" : "#c499ff"
                        Behavior on height {NumberAnimation {duration:65}}
                    }
                }
            }
            HudButton { x:239; anchors.verticalCenter:parent.verticalCenter; circle:true; height:40; glyph:"\uE720"; hint:"Mute and open chat"; onClicked:assistant.mute() }
            HudButton { x:283; anchors.verticalCenter:parent.verticalCenter; circle:true; glyph:"\uE711"; hint:"Stop listening"; onClicked:{assistant.mute();assistant.showMode("orb")} }
        }
    }
    Rectangle {
        id:glass
        anchors.fill:parent; anchors.margins:8
        visible: win.panel
        opacity: win.width > 350 && win.height > 380 ? 1 : 0
        Behavior on opacity {NumberAnimation{duration:150}}
        radius:26
        gradient: Gradient {
            GradientStop {position:0; color:"#f4362b4d"}
            GradientStop {position:.45; color:"#f2201c35"}
            GradientStop {position:1; color:"#fa171529"}
        }
        border.color:"#917f719d"; border.width:1
        Rectangle {anchors.fill:parent; anchors.margins:1; radius:25; color:"transparent"; border.color:"#15ffffff"}
        Item {
            id:bar
            width:parent.width; height:54
            Handle {anchors.fill:parent}
            Orb {x:12;y:6;width:42;height:42;running:false}
            Text {x:57;anchors.verticalCenter:parent.verticalCenter;text:"JARVIS";color:"#faf6ff";font.pixelSize:17;font.weight:Font.Bold;font.letterSpacing:.9}
            Row {
                anchors { right:parent.right;rightMargin:13;verticalCenter:parent.verticalCenter }
                spacing:6
                HudButton { glyph:"\uE712"; hint:"More options"; circle:true; fill:"#06000000"; onClicked:options.open() }
                HudButton { objectName:"collapse"; glyph:"\uE921"; hint:"Collapse to orb"; circle:true; fill:"#06000000"; onClicked:assistant.showMode("orb") }
                HudButton { glyph:"\uE8BB";hint:"Quit JARVIS";circle:true;fill:"#06000000";onClicked:assistant.close() }
            }
            Rectangle { anchors.bottom:parent.bottom; x:1; width:parent.width-2; height:1; color:"#1dffffff" }
        }
        Popup {
            id:options; x:glass.width-218; y:46; width:200
            padding:8; closePolicy:Popup.CloseOnEscape | Popup.CloseOnPressOutside
            background:Rectangle {color:"#302841";radius:14;border.color:"#77638b"}
            contentItem:Column {
                spacing:4
                Repeater {
                    model:[["Commands","/help"],["Preferences","/memory"],["Projects","/project"],["Reset chat","/reset"]]
                    HudButton { required property var modelData; text:modelData[0];width:184;enabled:!win.ui.busy&&!win.turn;onClicked:{options.close();assistant.send(modelData[1])} }
                }
                HudButton {width:184;text:win.voice?"Pause voice":"Enable wake words"; enabled:!win.ui.task&&!win.ui.busy
                    onClicked:{options.close();if(win.voice)assistant.mute();else assistant.listen(false)} }
            }
        }
        Item {
            id:hero
            anchors { top:bar.bottom; horizontalCenter:parent.horizontalCenter }
            width:parent.width
            height: win.idle ? 265 : win.ui.task ? 126 : 106
            Orb {
                id:face
                width:win.idle ? 226 : win.ui.task ? 110 : 92
                height:width
                y:win.idle?8:-5
                anchors.horizontalCenter:parent.horizontalCenter
                active:win.ui.busy || win.turn
                energy:win.level
            }
            Text {
                anchors {horizontalCenter:parent.horizontalCenter;bottom:parent.bottom;bottomMargin:4}
                text:win.status; font.pixelSize:win.idle?23:18; font.weight:Font.DemiBold
                color:win.ui.seconds>=0?"#ff97a6":"#faf6ff"
            }
        }
        Column {
            visible:win.idle
            anchors {top:hero.bottom;topMargin:9;horizontalCenter:parent.horizontalCenter}
            spacing:24
            Text {anchors.horizontalCenter:parent.horizontalCenter; text:"Type a message or tap the microphone.";font.pixelSize:14;color:"#bfb5d1"}
            Row {
                anchors.horizontalCenter:parent.horizontalCenter; spacing:10
                HudButton {objectName:"sample";text:"Sample report";glyph:"\uE9F9";onClicked:assistant.send("Create a sample sales report")}
                HudButton {text:"Projects";glyph:"\uE838";onClicked:assistant.send("/project")}
            }
        }
        ListView {
            id:chat; objectName:"conversation"
            visible: !win.idle
            anchors {top:hero.bottom;bottom:actions.top;left:parent.left;right:parent.right;leftMargin:21;rightMargin:17;topMargin:7;bottomMargin:6}
            clip:true; spacing:12
            model:win.ui.messages
            onCountChanged: Qt.callLater(positionViewAtEnd)
            onHeightChanged: Qt.callLater(positionViewAtEnd)
            ScrollBar.vertical: ScrollBar {width:6}
            delegate: Column {
                required property var modelData
                width:chat.width-12;spacing:3
                Text { text:modelData.role.toUpperCase(); font.pixelSize:10; font.letterSpacing:1.5; font.bold:true; color:modelData.role==="You"?"#ada4be":"#cb9aff" }
                TextEdit {
                    width:parent.width;text:modelData.body;textFormat:TextEdit.PlainText
                    readOnly:true;selectByMouse:true;wrapMode:TextEdit.Wrap;color:"#f2edfc"
                    font.pixelSize:14;selectionColor:"#744d9f"
                }
            }
        }
        Column {
            id:actions
            anchors {bottom:composer.top;bottomMargin:12;left:parent.left;right:parent.right;leftMargin:21;rightMargin:21}
            spacing:8
            Repeater {
                model:win.ui.steps
                Row {
                    required property string modelData
                    required property int index
                    spacing:10
                    Text { font.family:"Segoe MDL2 Assets";font.pixelSize:16;color:index<win.ui.done?"#63e4bb":"#ca9aff";text:index<win.ui.done?"\uE930":"\uEA3A" }
                    Text {text:modelData;textFormat:Text.PlainText;width:actions.width-28;elide:Text.ElideRight;color:"#ece6fb";font.pixelSize:14}
                }
            }
            Rectangle {
                visible:win.ui.steps.length>0
                width:parent.width;height:5;radius:3;color:"#45405d"
                Rectangle {height:5;radius:3;width:parent.width*win.ui.done/Math.max(1,win.ui.steps.length); color:"#c393fd";Behavior on width{NumberAnimation{duration:220}}}
            }
            Row {
                visible:win.ui.task!=="" && !win.ui.busy && !win.ui.paused
                spacing:9
                HudButton {text:win.ui.task==="report"?"Confirm report":"Confirm action";fill:"#583e80";onClicked:assistant.send(win.ui.task==="report"?"confirm report":"confirm action")}
                HudButton {visible:win.ui.task==="report";text:"Next step";onClicked:assistant.send("next report step")}
            }
            HudButton {visible:win.ui.seconds>=0; text:"Cancel shutdown";fill:"#803548";onClicked:assistant.cancelShutdown()}
        }
        Rectangle {
            id:composer
            anchors {left:parent.left;right:parent.right;bottom:parent.bottom;leftMargin:17;rightMargin:17;bottomMargin:57}
            height:49;radius:15; color:"#a637314c";border.color:input.activeFocus?"#937bb4":"#59506e"
            TextField {
                id:input; objectName:"message"
                anchors {left:parent.left;leftMargin:9;right:mic.left;verticalCenter:parent.verticalCenter}
                font.pixelSize:14; maximumLength:2000; color:"#f8f5ff";placeholderTextColor:"#bbb3cf"
                placeholderText:win.turn?"Mute to type…":win.ui.task?"Add instructions…":"Ask anything…"
                background:null
                onAccepted:win.send()
            }
            HudButton {id:mic;objectName:"mic";anchors {right:sendButton.left;rightMargin:5;verticalCenter:parent.verticalCenter}
                glyph:win.voice?"\uEC54":"\uE720";circle:true; fill:win.voice?"#67418a":"#05000000"
                enabled:!win.ui.busy&&!win.ui.task;hint:win.voice?"Mute microphone":"Start voice conversation"
                onClicked:win.toggleVoice()}
            HudButton {id:sendButton;objectName:"send"; anchors {right:parent.right;rightMargin:7;verticalCenter:parent.verticalCenter}
                glyph:"\uE74A";fill:"#cea3ff";ink:"#241936";circle:true;enabled:!win.ui.busy&&!win.turn;hint:"Send";onClicked:win.send()}
        }
        Row {
            anchors {left:parent.left;leftMargin:23;bottom:parent.bottom;bottomMargin:20}
            spacing:9
            Rectangle {anchors.verticalCenter:parent.verticalCenter;width:8;height:8;radius:4;color:"#5fe4ad"}
            Text {text:win.voice?"Voice on":"Local mode";color:"#eae5fa";font.pixelSize:13}
        }
        Row {
            anchors {right:parent.right;rightMargin:18;bottom:parent.bottom;bottomMargin:12}
            spacing:8
            HudButton { visible:win.ui.task==="report" || win.voice; glyph:win.ui.paused?"\uE768":"\uE769"
                text:win.ui.paused?"Resume":"Pause";enabled:!win.ui.stopping;onClicked:if(win.voice) assistant.mute(); else assistant.pause() }
            HudButton {visible:win.ui.task!==""||win.ui.busy||win.voice;glyph:"\uE71A";text:"Stop";ink:"#ff899f"
                hint:"Stop pending work. Started actions may finish.";enabled:!win.ui.stopping;onClicked:assistant.stop()}
            HudButton {visible:!win.ui.task&&!win.ui.busy&&!win.voice;glyph:"\uE995";text:"Wake words";hint:"Enable wake listening";onClicked:assistant.listen(false)}
        }
    }
}
