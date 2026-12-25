import QtQuick

Item {
    id: orb
    property bool active: false
    property real energy: 0
    property bool running: true
    property real t: 0
    property real density: width > 115 ? 1 : width > 62 ? .78 : .48
    Timer {
        running: orb.visible && orb.running
        repeat: true
        interval: orb.active ? 40 : 75
        onTriggered: {
            orb.t += orb.active ? .043 : .023
            dust.requestPaint()
        }
    }
    Canvas {
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onPaint: {
            let p = getContext("2d")
            p.clearRect(0,0,width,height)
            let f = p.createRadialGradient(width*.5,height*.5,0,width*.5,height*.5,width*.5)
            f.addColorStop(0,"#382050")
            f.addColorStop(.49,"#ab562087")
            f.addColorStop(.69,"#60632298")
            f.addColorStop(1,"#005721b1")
            p.fillStyle = f
            p.fillRect(0,0,width,height)
        }
    }
    Canvas {
        id: dust
        anchors.fill: parent
        renderStrategy: Canvas.Threaded
        onPaint: {
            let ctx = getContext("2d")
            ctx.clearRect(0,0,width,height)
            let d = orb.density, t = orb.t, w = width/2
            let m = Math.floor(54*d), n = Math.floor(98*d)
            let r = w*(.635 + .018*Math.sin(t*1.7) + .054*orb.energy)
            let colors = ["#6446ae","#8457ed","#ab6bff","#dc92ff","#f5beff","#fff3ff"]
            for (let i=1; i<m; i++) {
                let u = Math.PI*i/m, a = Math.sin(u), b = Math.cos(u)
                let count = Math.round(n*Math.pow(a,.8))
                for (let j=0; j<count; j++) {
                    let v = Math.PI*2*(j+.5*(i%2))/count+t*.21
                    let x = a*Math.cos(v), y = b, z = a*Math.sin(v)
                    let fold = Math.sin(5*x+2*y+t)*Math.cos(4*y+3*z-t*.83)
                    let s = r*(1+.175*fold+.066*Math.sin(7*z-3*x+t*1.2))
                    let xx = w+s*(.9*x-.436*y)
                    let yy = w+s*(.436*x+.9*y+.06*Math.sin(6*x+t))
                    let shine = Math.max(0,Math.min(1,.36+.35*z-.24*y+.21*fold+.25*Math.cos(4*x+3*y-t)))
                    if (z<0) shine *= .45
                    let sz = (.5+shine*1.18)*Math.max(.63,width/178)
                    ctx.globalAlpha = z < 0 ? .36 : .66+.34*shine
                    ctx.fillStyle = colors[Math.min(5,Math.floor(shine*6))]
                    ctx.fillRect(xx,yy,sz,sz)
                }
            }
            ctx.globalAlpha = 1
        }
    }
}
