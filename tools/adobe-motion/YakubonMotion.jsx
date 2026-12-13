// YAKUBON | After Effects ExtendScript. No network, no file writes.
// C10 only. Coordinates are in a 540 x 960 design space. Replace paths for new plates.
(function () {
    var fps=24, seconds=5, pi=Math.PI;
    var routes=[
        {count:20, turns:2, width:15, p:[[48,637],[84,563],[169,530],[250,507],[324,486],[376,461],[417,432],[449,441],[463,477],[465,541],[479,628]]},
        {count:15, turns:2, width:11, p:[[134,445],[144,365],[209,328],[275,317],[346,319],[398,344],[436,382],[462,432],[466,493],[470,553],[480,626]]}
    ];
    function spline(p,u) {
        var t=u*(p.length-1), i=Math.min(p.length-2,Math.floor(t)), v=t-i, out=[];
        for(var j=0;j<2;j++){
            var a=p[Math.max(0,i-1)][j],b=p[i][j],c=p[i+1][j],d=p[Math.min(p.length-1,i+2)][j];
            out[j]=b+0.5*v*(c-a+v*(2*a-5*b+4*c-d+v*(3*(b-c)+d-a)));
        }
        return out;
    }
    // Resample by arc length to avoid speed jumps at unevenly spaced control points.
    function bake(r){
        var a=[r.p[0]],s=[0],i,j,x,y;
        for(i=1;i<=500;i++){
            a[i]=spline(r.p,i/500); x=a[i][0]-a[i-1][0]; y=a[i][1]-a[i-1][1];
            s[i]=s[i-1]+Math.sqrt(x*x+y*y);
        }
        r.map=[];
        for(i=0,j=1;i<=500;i++){
            var l=s[500]*i/500;
            while(j<500 && s[j]<l)j++;
            var angle=Math.atan2(a[j][1]-a[j-1][1],a[j][0]-a[j-1][0]);
            r.map.push([a[j][0]+(l-s[j])*Math.cos(angle),a[j][1]+(l-s[j])*Math.sin(angle),angle]);
        }
    }
    for(var k=0;k<routes.length;k++)bake(routes[k]);
    function frame(level,f) {
        var t=f/(fps*seconds), w=2*pi*t, wave=Math.sin(w), deep=level===3;
        var z=level===2?1:1+(deep?0.24:0.15)*(1-Math.cos(w))/2;
        var cx=540-(z-1)*168+(deep?12*wave:0), cy=960+(z-1)*26;
        var layers=[ [cx,cy,z,z,0,1] ];
        if(level===1)return layers;
        for(var n=0;n<routes.length;n++){
            var r=routes[n];
            for(var i=0;i<r.count;i++){
                var seed=i*2.39996+n*4, depth=deep?Math.sin(seed):0;
                var u=(1+i/r.count+t*r.turns+0.009*Math.sin(w*8)+0.003*Math.sin(seed))%1;
                var j=Math.min(499,Math.floor(u*500)),v=u*500-j, a=r.map[j],b=r.map[j+1];
                var bend=a[2], off=r.width*Math.cos(seed+u*3.2);
                var x=a[0]+(b[0]-a[0])*v-off*Math.sin(bend);
                var y=a[1]+(b[1]-a[1])*v+off*Math.cos(bend);
                var alpha=Math.min(1,13*u,12*(1-u))*(deep?0.78+0.20*depth:0.92);
                var size=z*(0.89+0.09*Math.sin(seed*3)+0.22*depth);
                // Depth planes projected to screen. Keep parallax smaller than lumen clearance.
                layers.push([cx+(x-270)*2*z+depth*wave*11,cy+(y-480)*2*z+depth*(1-Math.cos(w))*3,
                    size,size*(0.66+0.22*Math.sin(seed+u*12)),bend*180/pi+23*Math.sin(seed+u*10),alpha,depth,n,u]);
            }
        }
        return layers;
    }
    var rings=[ [0,0,50,[0.43,0.012,0.037]], [0,-2,47,[0.88,0.048,0.06]],
        [-1,-4,42,[1,0.22,0.16]], [0,-2,39,[0.91,0.055,0.058]],
        [0,0,29,[0.76,0.018,0.033]], [0,1,23,[0.58,0.008,0.026]],
        [0,0,17,[0.49,0.012,0.028]], [-8,-18,6,[1,0.76,0.59]] ];
    if(typeof module!=="undefined" && module.exports){
        module.exports={frame:frame,fps:fps,seconds:seconds,rings:rings};return;
    }
    function choose(msg){
        var file=File.openDialog(msg);
        if(!file)return null;
        if(!/\.(jpg|jpeg|png|tif|tiff)$/i.test(file.name))throw Error("静止画を選択してください");
        return file;
    }
    function build(original,clean){
        if(!app.project)app.newProject();
        var proj=app.project, folder=proj.items.addFolder("YAKUBON C10");
        function comp(name,w,h,d){
            var c=proj.items.addComp(name,w,h,1,d,fps);c.parentFolder=folder;return c;
        }
        function still(file){
            var it=proj.importFile(new ImportOptions(file));it.parentFolder=folder;
            if(Math.abs(it.width/it.height-9/16)>0.005)throw Error("縦9:16の画像が必要です");
            return it;
        }
        var orig=still(original),plate=still(clean);
        var cell=comp("RBC",64,64,seconds), shape=cell.layers.addShape();
        shape.property("ADBE Transform Group").property("ADBE Position").setValue([32,32]);
        for(var i=0;i<rings.length;i++){
            var ring=rings[i],group=shape.property("ADBE Root Vectors Group").addProperty("ADBE Vector Group");
            var g=group.property("ADBE Vectors Group"),e=g.addProperty("ADBE Vector Shape - Ellipse");
            e.property("ADBE Vector Ellipse Size").setValue([ring[2],ring[2]]);
            e.property("ADBE Vector Ellipse Position").setValue([ring[0],ring[1]]);
            g.addProperty("ADBE Vector Graphic - Fill").property("ADBE Vector Fill Color").setValue(ring[3]);
            group.moveTo(1);
        }
        var master=comp("C10 L1 L2 L3",1080,1920,seconds*3);
        for(var level=1;level<=3;level++){
            var c=comp("C10 L"+level,1080,1920,seconds), bg=level===1?orig:plate;
            var frames=[],times=[],f;
            for(f=0;f<fps*seconds;f++){times.push(f/fps);frames.push(frame(level,f));}
            var order=[];
            for(i=1;i<frames[0].length;i++)order.push(i);
            order.sort(function(a,b){return frames[0][a][6]-frames[0][b][6];});order.unshift(0);
            for(var j=0;j<order.length;j++){
                var idx=order[j], layer=c.layers.add(idx?cell:bg), tr=layer.property("ADBE Transform Group");
                var xy=[],sc=[],ang=[],op=[],m=idx?100:108000/bg.width, h=idx?100:192000/bg.height;
                for(f=0;f<frames.length;f++){
                    var q=frames[f][idx];
                    xy.push([q[0],q[1]]);sc.push([q[2]*m,q[3]*h]);ang.push(q[4]);op.push(q[5]*100);
                }
                tr.property("ADBE Position").setValuesAtTimes(times,xy);
                tr.property("ADBE Scale").setValuesAtTimes(times,sc);
                if(idx){
                    tr.property("ADBE Rotate Z").setValuesAtTimes(times,ang);
                    tr.property("ADBE Opacity").setValuesAtTimes(times,op);
                    layer.name="RBC "+idx;
                }
            }
            var clip=master.layers.add(c);clip.startTime=(level-1)*seconds;
        }
        master.openInViewer();
    }
    try {
        var original=choose("1/2 C10 原画（赤血球あり）");
        if(!original)return;
        var clean=choose("2/2 C10 同じ構図の背景（赤血球なし）");
        if(!clean)return;
        if(original.fsName===clean.fsName)throw Error("別々の画像を選択してください");
        app.beginUndoGroup("YAKUBON Motion");
        try{build(original,clean);}finally{app.endUndoGroup();}
    }catch(err){alert("YAKUBON: "+err.toString()+" line "+err.line);}
}());
