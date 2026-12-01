"""Shared Matplotlib canvas with cursor zoom, drag pan, box zoom and blitted hover."""
import math
import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.backend_bases import MouseButton
from matplotlib.lines import Line2D


class InteractiveCanvas(FigureCanvasQTAgg):
    def __init__(self, figure):
        super().__init__(figure)
        from matplotlib import rcParams, font_manager
        available={f.name for f in font_manager.fontManager.ttflist}
        preferred=[n for n in ("Microsoft JhengHei","Microsoft YaHei","Noto Sans CJK TC","Noto Sans CJK SC","SimHei") if n in available]
        if preferred: rcParams["font.sans-serif"] = list(dict.fromkeys(preferred+list(rcParams["font.sans-serif"])))
        self.digits = 2
        self._drag = None
        self._home = {}
        self._hover = {}
        self._background = None
        for event, method in (("draw_event", self._on_draw), ("scroll_event", self._zoom),
                              ("button_press_event", self._press), ("button_release_event", self._release),
                              ("motion_notify_event", self._motion), ("figure_leave_event", self._leave),
                              ("pick_event", self._pick)):
            self.mpl_connect(event, method)

    def _on_draw(self, event):
        axes = [ax for ax in self.figure.axes if ax.get_navigate() and ax.get_label() != '<colorbar>']
        self._home = {ax: self._home.get(ax, (ax.get_xlim(), ax.get_ylim())) for ax in axes}
        self._hover = {ax: v for ax, v in self._hover.items() if ax in axes and v[0].axes is ax and v[0] in ax.get_children()}
        for ax in axes:
            for legend in [ax.get_legend()]:
                if legend:
                    labels = {line.get_label(): line for line in ax.lines if not line.get_label().startswith('_')}
                    for text in legend.get_texts():
                        if text.get_text() in labels:
                            text.set_picker(True)
                            text.set_alpha(1 if labels[text.get_text()].get_visible() else .35)
            if ax not in self._hover:
                v = Line2D([0,0], [0,1], transform=ax.get_xaxis_transform(), color='gray', linewidth=.7, linestyle=':', visible=False, animated=True)
                h = Line2D([0,1], [0,0], transform=ax.get_yaxis_transform(), color='gray', linewidth=.7, linestyle=':', visible=False, animated=True)
                ax.add_artist(v); ax.add_artist(h)
                for line in (v,h): line.set_in_layout(False); line.set_clip_path(ax.patch)
                tip = ax.text(.02,.98,'',transform=ax.transAxes,va='top',ha='left',fontsize=8,animated=True,visible=False,bbox={'facecolor':'white','alpha':.88,'edgecolor':'gray','pad':3},zorder=50)
                tip.set_in_layout(False)
                self._hover[ax] = (v,h,tip)
        self._background = self.copy_from_bbox(self.figure.bbox)

    def reset_interaction(self):
        self._home.clear()
        self._hover.clear()
        self._background = None
        self._drag = None

    def _active(self, event):
        return event.inaxes in self._home and not (self.toolbar and self.toolbar.mode)

    def _zoom(self, event):
        if not self._active(event) or event.xdata is None or event.ydata is None:
            return
        ax = event.inaxes
        factor = .8 if event.step > 0 else 1.25
        for get, setlim, anchor in ((ax.get_xlim, ax.set_xlim, event.xdata), (ax.get_ylim, ax.set_ylim, event.ydata)):
            a,b = get()
            setlim(anchor+(a-anchor)*factor, anchor+(b-anchor)*factor)
        self.draw_idle()

    def _press(self, event):
        if not self._active(event) or event.xdata is None:
            return
        ax = event.inaxes
        if event.dblclick:
            ax.set_xlim(self._home[ax][0]); ax.set_ylim(self._home[ax][1]); self.draw_idle(); return
        if event.button not in (MouseButton.LEFT, MouseButton.RIGHT):
            return
        # Save the original inverse transform so pan does not accumulate errors.
        self._drag = (ax, event.button, event.x, event.y, ax.get_xlim(), ax.get_ylim(), ax.transData.inverted().frozen())

    def _release(self, event):
        drag, self._drag = self._drag, None
        if drag is None:
            return
        ax, button, x, y, xl, yl, inverse = drag
        if button == MouseButton.RIGHT:
            if self.toolbar:
                self.toolbar.remove_rubberband()
            if abs(event.x-x)>5 and abs(event.y-y)>5:
                a,b = inverse.transform([(x,y),(event.x,event.y)])
                xx=sorted((a[0],b[0])); yy=sorted((a[1],b[1]))
                ax.set_xlim(xx if xl[0]<xl[1] else xx[::-1]); ax.set_ylim(yy if yl[0]<yl[1] else yy[::-1]); self.draw_idle()

    def _motion(self, event):
        if self._drag:
            ax,button,x,y,xl,yl,inverse=self._drag
            if button == MouseButton.LEFT:
                a,b=inverse.transform([(x,y),(event.x,event.y)])
                dx,dy=a-b
                ax.set_xlim(xl[0]+dx,xl[1]+dx); ax.set_ylim(yl[0]+dy,yl[1]+dy); self.draw_idle()
            elif self.toolbar:
                self.toolbar.draw_rubberband(event,x,y,event.x,event.y)
            return
        if not self._active(event) or event.xdata is None or self._background is None:
            self._leave(event); return
        ax=event.inaxes
        v,h,tip=self._hover[ax]
        self.restore_region(self._background)
        v.set_xdata([event.xdata]*2); h.set_ydata([event.ydata]*2)
        for artist in (v,h):
            artist.set_visible(True); ax.draw_artist(artist); artist.set_visible(False)
        text=ax.format_coord(event.xdata,event.ydata)
        # Report actual nearest visible line observations, not interpolated values.
        values=[]
        for line in ax.lines:
            if line in (v,h) or not line.get_visible() or line.get_label().startswith('_'):
                continue
            xs=np.asarray(line.get_xdata(orig=False),dtype=float); ys=np.asarray(line.get_ydata(orig=False),dtype=float)
            valid=np.isfinite(xs)&np.isfinite(ys)
            if valid.any():
                i=np.argmin(np.abs(xs[valid]-event.xdata)); values.append(f'{line.get_label()}: {ys[valid][i]:,.{self.digits}f}')
        tip.set_text(text + ("\n"+"\n".join(values) if values else ""))
        # Place near pointer, flip at the available plot edges.
        px, py = ax.transAxes.inverted().transform((event.x,event.y))
        tip.set_position((min(.98,max(.02,px + (.025 if px < .5 else -.025))), min(.98,max(.02,py + (.035 if py < .5 else -.035)))))
        tip.set_ha('left' if px < .5 else 'right'); tip.set_va('bottom' if py < .5 else 'top')
        tip.set_visible(True)
        bbox=tip.get_window_extent(self.get_renderer()); area=self.figure.bbox
        dx=max(0,area.x0+3-bbox.x0)-max(0,bbox.x1-area.x1+3)
        dy=max(0,area.y0+3-bbox.y0)-max(0,bbox.y1-area.y1+3)
        if dx or dy:
            pos=ax.transAxes.transform(tip.get_position())
            tip.set_position(ax.transAxes.inverted().transform((pos[0]+dx,pos[1]+dy)))
        ax.draw_artist(tip); tip.set_visible(False)
        self.blit(self.figure.bbox)
        if self.toolbar: self.toolbar.set_message(text)

    def _leave(self,event):
        if self._background is not None:
            self.restore_region(self._background); self.blit(self.figure.bbox)

    def _pick(self,event):
        artist=event.artist
        if not hasattr(artist,'get_text'):
            return
        for ax in self.figure.axes:
            legend=ax.get_legend()
            if legend and artist in legend.get_texts():
                for line in ax.lines:
                    if line.get_label()==artist.get_text():
                        line.set_visible(not line.get_visible()); artist.set_alpha(1 if line.get_visible() else .35)
                # Recompute only the visible line limits; preserve the X zoom.
                limits=[]
                x0,x1=sorted(ax.get_xlim())
                for line in ax.lines:
                    if not line.get_visible() or line.get_label().startswith('_'): continue
                    xs=np.asarray(line.get_xdata(orig=False),dtype=float); ys=np.asarray(line.get_ydata(orig=False),dtype=float)
                    mask=np.isfinite(xs)&np.isfinite(ys)&(xs>=x0)&(xs<=x1)
                    if mask.any(): limits.extend([float(ys[mask].min()),float(ys[mask].max())])
                if limits:
                    lo,hi=min(limits),max(limits); pad=max((hi-lo)*.06,abs(lo)*1e-6,1e-8)
                    ax.set_ylim(lo-pad,hi+pad)
                self.draw_idle(); break
