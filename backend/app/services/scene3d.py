"""Real headless 3D geometry, perspective projection, depth buffer and lighting.
Panda3D TinyDisplay renders all triangles on CPU; no display/GPU is required.
"""
import math,json
from pathlib import Path
from functools import lru_cache
from PIL import Image
from panda3d.core import (loadPrcFileData,GraphicsPipeSelection,GraphicsEngine,FrameBufferProperties,WindowProperties,GraphicsPipe,NodePath,Camera,PerspectiveLens,AmbientLight,DirectionalLight,Vec4,GeomVertexData,GeomVertexFormat,GeomVertexWriter,GeomTriangles,Geom,GeomNode)
loadPrcFileData('', 'load-display p3tinydisplay\naudio-library-name null\nnotify-level warning\ntextures-power-2 up')

@lru_cache(maxsize=4)
def sphere_mesh(segments=20,rings=12):
    data=GeomVertexData('sphere',GeomVertexFormat.getV3n3(),Geom.UHStatic);v=GeomVertexWriter(data,'vertex');n=GeomVertexWriter(data,'normal');tri=GeomTriangles(Geom.UHStatic)
    for j in range(rings+1):
        lat=math.pi*j/rings
        for i in range(segments+1):
            lon=2*math.pi*i/segments;p=(math.sin(lat)*math.cos(lon),math.sin(lat)*math.sin(lon),math.cos(lat));v.addData3(*p);n.addData3(*p)
    for j in range(rings):
        for i in range(segments):
            a=j*(segments+1)+i;b=a+segments+1;tri.addVertices(a,b,a+1);tri.addVertices(a+1,b,b+1)
    geo=Geom(data);geo.addPrimitive(tri);node=GeomNode('sphere');node.addGeom(geo);return node

def cube_mesh():
    data=GeomVertexData('cube',GeomVertexFormat.getV3n3(),Geom.UHStatic);v=GeomVertexWriter(data,'vertex');n=GeomVertexWriter(data,'normal');tri=GeomTriangles(Geom.UHStatic)
    faces=[((1,0,0),[(1,-1,-1),(1,1,-1),(1,1,1),(1,-1,1)]),((-1,0,0),[(-1,1,-1),(-1,-1,-1),(-1,-1,1),(-1,1,1)]),((0,1,0),[(-1,1,-1),(-1,1,1),(1,1,1),(1,1,-1)]),((0,-1,0),[(1,-1,-1),(1,-1,1),(-1,-1,1),(-1,-1,-1)]),((0,0,1),[(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]),((0,0,-1),[(-1,1,-1),(1,1,-1),(1,-1,-1),(-1,-1,-1)])]
    for k,(normal,points) in enumerate(faces):
        for p in points:v.addData3(*p);n.addData3(*normal)
        tri.addVertices(k*4,k*4+1,k*4+2);tri.addVertices(k*4,k*4+2,k*4+3)
    geo=Geom(data);geo.addPrimitive(tri);node=GeomNode('cube');node.addGeom(geo);return node
CUBE=None

def color(h):return tuple(int(h[i:i+2],16)/255 for i in (0,2,4))+(1,)

class Studio3D:
    def __init__(self,width=960,height=540):
        global CUBE
        if CUBE is None:CUBE=cube_mesh()
        self.width=width;self.height=height
        self.pipe=GraphicsPipeSelection.getGlobalPtr().makeDefaultPipe();self.engine=GraphicsEngine()
        fb=FrameBufferProperties();fb.setRgbColor(True);fb.setDepthBits(24)
        self.buffer=self.engine.makeOutput(self.pipe,'Lumina-3D',0,fb,WindowProperties.size(width,height),GraphicsPipe.BFRefuseWindow)
        if not self.buffer:raise RuntimeError('The local 3D software renderer could not initialize.')
        self.buffer.setClearColor(Vec4(.84,.92,.94,1));self.root=NodePath('Lumina-3D-world')
        self.cam=self.root.attachNewNode(Camera('Perspective-camera'));lens=PerspectiveLens();lens.setFov(42);lens.setAspectRatio(width/height);lens.setNearFar(.1,100);self.cam.node().setLens(lens)
        self.buffer.makeDisplayRegion().setCamera(self.cam)
        ambient=AmbientLight('soft-studio-ambient');ambient.setColor((.48,.48,.48,1));self.root.setLight(self.root.attachNewNode(ambient))
        sun=DirectionalLight('warm-key-light');sun.setColor((.9,.85,.72,1));light=self.root.attachNewNode(sun);light.setHpr(-35,-45,0);self.root.setLight(light)
        fill=DirectionalLight('cool-fill-light');fill.setColor((.25,.35,.45,1));light=self.root.attachNewNode(fill);light.setHpr(120,-20,0);self.root.setLight(light)
        self.world=None;self.animated=[];self.objects=[];self.scene_index=-1
    def obj(self,name,pos,scale,col,kind='sphere',parent=None):
        mesh=(CUBE if kind=='cube' else sphere_mesh()).makeCopy();node=(parent or self.world).attachNewNode(mesh);node.setName(name);node.setPos(*pos);node.setScale(*scale);node.setColor(*color(col));node.setTwoSided(True);self.objects.append(node);return node
    def face(self,parent,center=(0,-.95,0),size=1):
        x,y,z=center
        for sign in [-1,1]:self.obj('friendly-eye',(x+sign*.25*size,y,z+.13*size),(.085*size,.055*size,.12*size),'173649',parent=parent)
        # A smile formed by small 3D bead meshes attached to the character.
        for i in range(7):
            a=math.pi+.25+i*(math.pi-.5)/6
            self.obj('smile',(x+.23*size*math.cos(a),y-.02*size,z+.15*size*math.sin(a)),(.026*size,.025*size,.026*size),'173649',parent=parent)
    def plant(self,x=0,y=0):
        root=self.world.attachNewNode('Growing-plant-character');root.setPos(x,y,0)
        self.obj('terracotta-pot',(0,0,.3),(.64,.57,.45),'C98964',parent=root)
        self.obj('soil',(0,0,.76),(.58,.5,.07),'6C5141',parent=root)
        self.obj('stem',(0,0,1.4),(.10,.10,.83),'3C9857',parent=root)
        for sign,z in [(-1,1.5),(1,2.1),(-1,2.7)]:
            leaf=self.obj('leaf',(.45*sign,0,z),(.75,.28,.32),'61B967' if sign>0 else '3B9E63',parent=root);leaf.setR(sign*25)
        self.obj('plant-head',(0,0,2.75),(.54,.36,.51),'69BC73',parent=root)
        self.face(root,(0,-.36,2.67),.65)
        self.animated.append(('sway',root,root.getPos(),0));return root
    def cloud(self,x,y,z):
        root=self.world.attachNewNode('Cloud-droplet-cluster');root.setPos(x,y,z)
        for xx,zz,r in [(-.55,0,.52),(0,.2,.7),(.62,0,.48)]:self.obj('cloud-volume',(xx,0,zz),(r,.48,r*.75),'F3F9F7',parent=root)
        self.animated.append(('cloud',root,root.getPos(),0));return root
    def setup(self,scene,index):
        if self.world:self.world.removeNode()
        self.world=self.root.attachNewNode('Scene-'+str(index));self.animated=[];self.objects=[];self.scene_index=index;visual=scene['visual']
        self.obj('floating-diorama-base',(0,0,-.5),(5.5,3.3,.36),'A5C797')
        self.obj('rounded-ground',(0,0,-.14),(5.35,3.2,.13),'B9D5A7')
        if visual in {'plant','sunlight','air','water'}:
            self.plant();sun=self.obj('Sun-character',(-3,1,4.1),(.7,.7,.7),'FFD15F');self.face(sun,size=.75)
            self.animated.append(('sun',sun,sun.getPos(),0));self.cloud(3,1.2,3.5)
            if visual in {'sunlight','plant'}:
                for i in range(9):
                    n=self.obj('moving-light-energy',(-2,0,3.7),(.08,.08,.12),'FFE9A5');self.animated.append(('ray',n,None,i/9))
            if visual in {'water','plant'}:
                for i in range(7):
                    n=self.obj('water-to-roots',(-2,-.2,.25),(.13,.13,.2),'4EAADA');self.animated.append(('water',n,None,i/7))
            if visual in {'air','plant'}:
                for i in range(6):
                    molecule=self.world.attachNewNode('Carbon-dioxide-in' if i<3 else 'Oxygen-out')
                    for j in [-1,0,1] if i<3 else [-1,1]:self.obj('molecule-atom',(j*.16,0,0),(.14,.14,.14),'DE8982' if j else '596E7A',parent=molecule)
                    self.animated.append(('co2' if i<3 else 'oxygen',molecule,None,(i%3)/3))
            if any('sugar' in x.lower() or 'சர்க்கரை' in x for x in scene['labels']) or visual=='plant':
                for i in range(4):
                    n=self.obj('sugar-food-cube',(1.7+(i%2)*.4,-.6,.3+(i//2)*.4),(.17,.17,.17),'F9E9C6','cube');self.animated.append(('sugar',n,n.getPos(),i))
        elif visual in {'cloud','rain','river'}:
            self.obj('river-water',(0,-.8,.05),(3.9,.75,.08),'54AEC7');self.obj('mountain',(-3,1.3,.8),(1.2,1,1.1),'75A69C')
            self.cloud(.3,.7,3.3);self.cloud(3,1.2,3.7)
            self.obj('Sun',( -3.4,.3,4),(.55,.55,.55),'FFD15F')
            for i in range(14):
                n=self.obj('rain-drop' if visual=='rain' else 'evaporation-particle',(0,0,1),(.08,.08,.16),'67BFD8');self.animated.append(('rain' if visual=='rain' else 'evaporate',n,None,i/14))
        elif visual in {'space','orbit'}:
            self.obj('Sun',(0,0,2),(.8,.8,.8),'FFD15F')
            for i,r in enumerate([1.7,2.7,3.8]):
                n=self.obj('orbiting-planet',(r,0,2),(.25+i*.12,)*3,['A6BAAE','4E95C1','DC9C79'][i]);self.animated.append(('orbit',n,None,i))
        elif visual in {'electricity','magnet'}:
            self.obj('battery',(-2.4,0,1),(.5,.45,1),'547E91','cube');self.obj('battery-positive',(-2.4,0,2.1),(.2,.2,.1),'E9C765','cube')
            for x,y,sx,sy in [(0,-.8,2.5,.04),(0,.8,2.5,.04),(-2.5,0,.04,.8),(2.5,0,.04,.8)]:self.obj('closed-circuit-wire',(x,y,.4),(sx,sy,.05),'6B8272','cube')
            self.obj('bulb-glass',(2.4,0,1.7),(.7,.7,.8),'FFE29B');self.obj('bulb-base',(2.4,0,.8),(.35,.35,.4),'678090','cube')
            for i in range(10):
                n=self.obj('electric-charge',(-2,0,.5),(.09,)*3,'FFE9A5');self.animated.append(('charge',n,None,i/10))
        else:
            for i,label in enumerate(scene['labels'][:3]):
                n=self.obj(label,((i-1)*2.5,0,1.6),(.8,.8,.8),['83B99B','E9C877','81B5CC'][i]);self.face(n,size=.65);self.animated.append(('idea',n,n.getPos(),i))
    def frame(self,scene,t,total,index):
        if index!=self.scene_index:self.setup(scene,index)
        # A slow moving perspective camera creates genuine parallax and reveals depth.
        a=math.radians(-7+14*t/total);self.cam.setPos(13*math.sin(a),-15*math.cos(a),8.4);self.cam.lookAt(0,0,1.8)
        for typ,n,p,k in self.animated:
            phase=(t*.2+k)%1
            if typ=='sway':n.setH(math.sin(t*1.8)*4);n.setScale(1+.025*math.sin(t))
            elif typ=='sun':n.setZ(p.z+math.sin(t)*.08)
            elif typ=='cloud':n.setX(p.x+math.sin(t*.5)*.18)
            elif typ=='ray':n.setPos(-2.7+phase*2.8,.2,3.8-phase*1.1)
            elif typ=='water':n.setPos(-2.7+phase*2.6,-.1,.12+.05*math.sin(phase*10))
            elif typ=='co2':n.setPos(3.8-phase*3.3,.1,2.6+math.sin(t+k)*.2)
            elif typ=='oxygen':n.setPos(.7+phase*3.1,-.4,2+phase*.8)
            elif typ=='sugar':n.setH(t*12+k*20);n.setZ(p.z+.04*math.sin(t*2+k))
            elif typ=='rain':n.setPos(-1.4+(k*7%3),-.2,3.1-phase*3)
            elif typ=='evaporate':n.setPos(-2+k*4,.1,phase*3.1);n.setScale(.7+.3*phase)
            elif typ=='orbit':
                r=1.7+k*1.05;a=t*(.6-k*.12)+k;n.setPos(r*math.cos(a),r*math.sin(a),2)
            elif typ=='charge':n.setPos(-2.3+phase*4.6,-.8,.5)
            elif typ=='idea':n.setZ(p.z+math.sin(t*1.6+k)*.15);n.setH(t*8)
        self.engine.renderFrame()
        texture=self.buffer.getScreenshot()
        return Image.frombytes('RGB',(self.width,self.height),bytes(texture.getRamImageAs('RGB'))).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    def save(self,folder):
        self.root.writeBamFile(str(folder/'scene3d.bam'))
        proof={'engine':'Panda3D TinyDisplay','projection':'perspective','renderer':'CPU triangle rasterizer with depth buffer','lighting':['ambient','warm directional key','cool directional fill'],'camera_motion':'14-degree orbit per shot','mesh_nodes':len(self.objects),'animated_nodes':len(self.animated),'triangle_count':sum(geom.getPrimitive(i).getNumPrimitives() for obj in self.objects for geom in obj.node().getGeoms() for i in range(geom.getNumPrimitives()))}
        (folder/'render3d.json').write_text(json.dumps(proof,indent=2))
    def close(self):self.engine.removeAllWindows();self.root.removeNode()
