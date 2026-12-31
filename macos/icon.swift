import AppKit

// Render the existing stack-of-pages mark at native macOS icon sizes.
let folder=URL(fileURLWithPath:CommandLine.arguments[1])
for points in [16,32,128,256,512] {
    for scale in [1,2] {
        let size = points * scale
        let bitmap=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:size,pixelsHigh:size,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:bitmap)
        let ctx=NSGraphicsContext.current!.cgContext
        ctx.scaleBy(x:CGFloat(size)/1024,y:CGFloat(size)/1024)
        let tile=NSBezierPath(roundedRect:NSRect(x:90,y:90,width:844,height:844),xRadius:198,yRadius:198)
        ctx.saveGState()
        ctx.setShadow(offset:CGSize(width:0,height:-16),blur:24,color:NSColor.black.withAlphaComponent(0.23).cgColor)
        NSColor.systemBlue.setFill(); tile.fill()
        ctx.restoreGState()
        NSGradient(starting:NSColor(calibratedRed:0.30,green:0.58,blue:1,alpha:1),ending:NSColor(calibratedRed:0.13,green:0.22,blue:0.83,alpha:1))!.draw(in:tile,angle:-65)
        for i in 0...2 {
            let y=CGFloat(355+i*155)
            let page=NSBezierPath()
            page.move(to:NSPoint(x:254,y:y))
            page.line(to:NSPoint(x:512,y:y-130))
            page.line(to:NSPoint(x:770,y:y))
            if i==2 {
                page.line(to:NSPoint(x:512,y:y+130))
                page.close()
                NSColor.white.setFill()
                page.fill()
            }
            page.lineWidth=52
            page.lineJoinStyle = .round
            page.lineCapStyle = .round
            NSColor.white.withAlphaComponent(0.55+CGFloat(i)*0.225).setStroke()
            page.stroke()
        }
        let name="icon_\(points)x\(points)"+(scale==2 ? "@2x":"")+".png"
        try bitmap.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
        NSGraphicsContext.current=nil
    }
}
