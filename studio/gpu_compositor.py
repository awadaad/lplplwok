"""Experimental fixed-shader BGR layer compositing, off by default.

No model-written GLSL, package installation, network access or renderer
integration. All blending is in the existing encoded BGR sample space, not
linear light. Context resources stay on their creating thread.
"""
from contextlib import ExitStack
from dataclasses import dataclass
import math
import numbers
import threading

import cv2
import numpy as np


MAX_LAYERS=3
MAX_DIM=4096
MAX_PIXELS=3840*2160


class CompositorUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Layer:
    bgra: np.ndarray  # straight alpha, uint8
    transform: np.ndarray  # source -> destination pixel-center homography
    opacity: float=1.


def _image(image,channels):
    if (not isinstance(image,np.ndarray) or image.dtype!=np.uint8 or image.ndim!=3
            or image.shape[2]!=channels or min(image.shape[:2])<1
            or max(image.shape[:2])>MAX_DIM or math.prod(image.shape[:2])>MAX_PIXELS):
        raise ValueError("Invalid or oversized compositor image")


def _prepare(background,layers):
    _image(background,3)
    if not isinstance(layers,(tuple,list)) or not 1<=len(layers)<=MAX_LAYERS:
        raise ValueError("Use one to three bounded layer transforms")
    prepared=[]
    for layer in layers:
        if not isinstance(layer,Layer):
            raise ValueError("Invalid compositor layer")
        _image(layer.bgra,4)
        matrix=np.asarray(layer.transform,dtype=np.float64)
        if matrix.shape!=(3,3) or not np.isfinite(matrix).all() or not np.any(matrix):
            raise ValueError("Invalid layer transform")
        matrix=matrix/np.abs(matrix).max()
        if np.linalg.cond(matrix)>1e8:
            raise ValueError("Ill-conditioned layer transform")
        inverse=np.linalg.inv(matrix)
        inverse/=np.abs(inverse[2]).max()
        if (not np.isfinite(inverse).all() or np.abs(inverse).max()>1e8 or
                isinstance(layer.opacity,(bool,np.bool_)) or not isinstance(layer.opacity,numbers.Real)
                or not math.isfinite(layer.opacity)
                or not 0<=layer.opacity<=1):
            raise ValueError("Invalid transform or layer opacity")
        prepared.append((layer.bgra,matrix,inverse,float(layer.opacity)))
    return prepared


def opaque_layer(bgr,transform,opacity=1.):
    """Use an ordinary camera/card frame as a straight-alpha opaque texture."""
    _image(bgr,3)
    return Layer(np.dstack((bgr,np.full(bgr.shape[:2],255,np.uint8))),transform,opacity)


def cpu_composite(background,layers):
    """Corrected OpenCV comparator; apply alpha before interpolation, only once.

    OpenCV's quantized bilinear sampling is retained for comparison with the
    existing renderer. No call site selects this experimental path yet.
    """
    prepared=_prepare(background,layers)
    h,w=background.shape[:2]
    output=background.copy()
    for pixels,matrix,_,opacity in prepared:
        alpha=pixels[...,3:4].astype(np.float32)/255*opacity
        premul=np.concatenate((pixels[...,:3].astype(np.float32)/255*alpha,alpha),axis=2)
        warped=cv2.warpPerspective(premul,matrix,(w,h),flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_CONSTANT,borderValue=(0,0,0,0))
        color=warped[...,:3]+output.astype(np.float32)/255*(1-warped[...,3:4])
        output=np.rint(np.clip(color,0,1)*255).astype(np.uint8)
    return output


_VERTEX="""#version 330
void main() {
    vec2 p=vec2(gl_VertexID==1 ? 3.0 : -1.0, gl_VertexID==2 ? 3.0 : -1.0);
    gl_Position=vec4(p,0.0,1.0);
}
"""


_FRAGMENT="""#version 330
uniform sampler2D background;
uniform sampler2D layer;
uniform vec3 inv0;
uniform vec3 inv1;
uniform vec3 inv2;
uniform float opacity;
out vec4 frag;

vec4 premul(ivec2 p) {
    ivec2 size=textureSize(layer,0);
    if(any(lessThan(p,ivec2(0))) || any(greaterThanEqual(p,size))) {
        return vec4(0.0);
    }
    vec4 c=texelFetch(layer,p,0);
    return vec4(c.rgb*c.a,c.a)*opacity;
}
void main() {
    // Texel indexing follows array rows, not display-screen coordinates:
    // uploads and readbacks use the same row order, so no flip is required.
    ivec2 p=ivec2(gl_FragCoord.xy);
    vec3 dst=vec3(vec2(p),1.0);
    float z=dot(inv2,dst);
    vec4 foreground=vec4(0.0);
    if(abs(z)>1e-8) {
        vec2 s=vec2(dot(inv0,dst),dot(inv1,dst))/z;
        vec2 size=vec2(textureSize(layer,0));
        if(all(greaterThanEqual(s,vec2(-1.0))) && all(lessThan(s,size))) {
            ivec2 base=ivec2(floor(s));
            vec2 f=fract(s);
            foreground=mix(mix(premul(base),premul(base+ivec2(1,0)),f.x),
                           mix(premul(base+ivec2(0,1)),premul(base+ivec2(1,1)),f.x),f.y);
        }
    }
    vec3 bg=texelFetch(background,p,0).rgb;
    frag=vec4(foreground.rgb+bg*(1.0-foreground.a),1.0);
}
"""


class LayerCompositor:
    """Optional one-context fixed GLSL 330 compositor. Explicitly enable to test.

    The caller owns the creating thread, selects the platform backend, and
    closes the context. Two bounded ping-pong RGBA8 targets avoid feedback
    hazards. Every call includes upload and readback, not native decoder IO.
    """
    def __init__(self,*,enabled=False,backend=None):
        if enabled is not True:
            raise CompositorUnavailable("ModernGL prototype is disabled")
        self.thread=threading.get_ident()
        self.ctx=self.program=self.vao=None
        try:
            import moderngl
            options=dict(require=330)
            if backend is not None:
                if backend!="egl":
                    raise ValueError("Only default or explicit EGL context is supported")
                options["backend"]=backend
            self.ctx=moderngl.create_standalone_context(**options)
            self.program=self.ctx.program(vertex_shader=_VERTEX,fragment_shader=_FRAGMENT)
            self.vao=self.ctx.vertex_array(self.program,[])
            self.mode=moderngl.TRIANGLES
            self.program["background"].value=0
            self.program["layer"].value=1
            self.backend=dict(backend=backend or "platform default",
                vendor=self.ctx.info.get("GL_VENDOR"),renderer=self.ctx.info.get("GL_RENDERER"),
                version=self.ctx.info.get("GL_VERSION"),version_code=self.ctx.version_code,
                package=moderngl.__version__)
        except Exception as exc:
            self.close()
            raise CompositorUnavailable("Optional OpenGL 3.3 context unavailable") from exc

    def _thread(self):
        if threading.get_ident()!=self.thread:
            raise RuntimeError("Compositor must run on its creating thread")

    def render(self,background,layers):
        self._thread()
        if self.ctx is None:
            raise CompositorUnavailable("Compositor is closed")
        prepared=_prepare(background,layers)
        h,w=background.shape[:2]
        limit=self.ctx.info["GL_MAX_TEXTURE_SIZE"]
        if max(h,w)>limit or any(max(pixels.shape[:2])>limit for pixels,*_ in prepared):
            raise ValueError("Layer dimensions exceed backend texture limit")
        base=np.dstack((background,np.full((h,w),255,np.uint8)))
        with ExitStack() as stack:
            def keep(obj):
                stack.callback(obj.release)
                return obj
            a=keep(self.ctx.texture((w,h),4,base.tobytes(),dtype="f1"))
            b=keep(self.ctx.texture((w,h),4,dtype="f1"))
            targets=[keep(self.ctx.framebuffer([a])),keep(self.ctx.framebuffer([b]))]
            buffers=[a,b]
            read=0
            self.ctx.viewport=(0,0,w,h)
            self.ctx.enable_only(0)
            for pixels,_,inverse,opacity in prepared:
                lh,lw=pixels.shape[:2]
                # Release each source texture at the end of its pass, not
                # after an unbounded accumulation of layer textures.
                source=self.ctx.texture((lw,lh),4,np.ascontiguousarray(pixels).tobytes(),dtype="f1")
                try:
                    buffers[read].use(location=0)
                    source.use(location=1)
                    self.program["inv0"].value=tuple(inverse[0])
                    self.program["inv1"].value=tuple(inverse[1])
                    self.program["inv2"].value=tuple(inverse[2])
                    self.program["opacity"].value=opacity
                    targets[1-read].use()
                    self.vao.render(self.mode,vertices=3)
                finally:
                    source.release()
                read=1-read
            data=targets[read].read(components=4,alignment=1,dtype="f1")
        return np.frombuffer(data,np.uint8).reshape(h,w,4)[...,:3].copy()

    def close(self):
        self._thread()
        for attr in ("vao","program","ctx"):
            resource=getattr(self,attr)
            if resource is not None:
                try:
                    resource.release()
                finally:
                    setattr(self,attr,None)

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()
