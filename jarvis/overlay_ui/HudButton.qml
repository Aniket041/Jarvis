import QtQuick
import QtQuick.Controls

Button {
    id: action
    property string glyph: ""
    property string hint: ""
    property color ink: "#efeafa"
    property color fill: "#15ffffff"
    property bool circle: false
    implicitHeight: 34
    implicitWidth: text ? label.implicitWidth + 26 : height
    activeFocusOnTab: true
    opacity: enabled ? 1 : .43
    Accessible.name: hint || text
    ToolTip.visible: hovered && hint !== "" && !pressed
    ToolTip.text: hint
    ToolTip.delay: 500
    background: Rectangle {
        radius: action.circle ? height/2 : 11
        color: action.down ? "#674c85" : action.hovered ? Qt.lighter(action.fill,1.3) : action.fill
        border.width: 1
        border.color: action.visualFocus ? "#debbff" : action.hovered ? "#93d4a8ff" : "#21ffffff"
        Behavior on color { ColorAnimation {duration:120} }
    }
    contentItem: Item {
        Row {
            id: label
            anchors.centerIn: parent
            spacing: 7
            Text {
                visible: action.glyph !== ""
                anchors.verticalCenter: parent.verticalCenter
                text: action.glyph
                font.family: "Segoe MDL2 Assets"
                font.pixelSize: action.text ? 13 : 16
                color: action.ink
            }
            Text {
                visible: action.text !== ""
                text: action.text
                color: action.ink
                font.pixelSize: 13
                font.weight: Font.Medium
            }
        }
    }
    HoverHandler { cursorShape: Qt.PointingHandCursor }
}
