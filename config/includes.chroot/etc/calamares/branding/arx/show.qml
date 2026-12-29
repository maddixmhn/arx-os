import QtQuick 2.0
import calamares.slideshow 1.0

Presentation {
    Slide {
        Image {
            anchors.fill: parent
            source: "desktop.png"
            fillMode: Image.PreserveAspectFit
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 16
            text: "ARX OS · Based on Debian 13\nآرکس بر پایهٔ دبیان ۱۳"
            horizontalAlignment: Text.AlignHCenter
            color: "white"
            style: Text.Outline
            styleColor: "black"
        }
    }
}
