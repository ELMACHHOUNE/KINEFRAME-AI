import { Link } from "react-router-dom";
import { ArrowRight, Camera, Clapperboard, Film, Frame, Layers3, PencilLine, ScanLine, Sparkles, Timer, WandSparkles } from "lucide-react";
import { Button } from "@/components/ui/button";

const workflow = [
  { icon: PencilLine, title: "Preserve the drawing", text: "Original panels stay untouched while a separate cinematic animation layer is generated." },
  { icon: ScanLine, title: "Detect panels", text: "OpenCV contour detection finds outer panels, extracts thumbnails, suppresses nested artwork, and builds reading order." },
  { icon: Sparkles, title: "Analyze cinematic intent", text: "Real rule-based AI returns shot size, angle, composition, duration, camera movement, transition, confidence, and uncertainty." },
  { icon: Clapperboard, title: "Render a real animatic", text: "A timeline-authoritative FFmpeg renderer produces downloadable MP4 or WebM with progress, cancellation, and retries." },
];

const features = [
  { icon: Camera, title: "Camera Director", text: "Start and end framing, normalized keyframes, easing, rotation, shake, dolly, pan, tilt, zoom, and original-art preservation." },
  { icon: Timer, title: "Integer-frame timing", text: "Everything converts at API/UI boundaries. The same timeline drives preview and render." },
  { icon: Layers3, title: "Editable shots", text: "Adjust name, duration, shot size, angle, movement, transition, review status, and notes per panel." },
  { icon: Film, title: "Production deliverables", text: "Exports include MP4, WebM, timeline JSON, shot list, camera report, analysis report, PDF, ZIP, SRT, and contact sheet." },
];

export function Landing() {
  return (
    <div className="min-h-screen overflow-hidden bg-background text-ink">
      <header className="sticky top-0 z-40 border-b border-line/70 bg-background/85 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-5 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center border border-accent/50 bg-accent/10 text-accentHover"><Film size={15} /></span>
            <span className="font-display font-semibold tracking-tight">KINEFRAME AI</span>
          </Link>
          <nav className="hidden items-center gap-7 text-sm text-muted md:flex">
            <a href="#workflow" className="hover:text-ink">Workflow</a>
            <a href="#features" className="hover:text-ink">Features</a>
            <a href="#privacy" className="hover:text-ink">Privacy</a>
          </nav>
          <div className="flex items-center gap-2">
            <Button asChild variant="ghost" size="sm"><Link to="/login">Sign in</Link></Button>
            <Button asChild size="sm"><Link to="/register">Create your first animatic</Link></Button>
          </div>
        </div>
      </header>

      <section className="relative border-b border-line">
        <div className="absolute inset-0 bg-grid-fine bg-grid-fine opacity-45" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_20%,rgb(139_92_246/0.13),transparent_32rem)]" />
        <div className="relative mx-auto grid max-w-7xl gap-12 px-5 pb-20 pt-16 lg:grid-cols-[1.05fr_0.95fr] lg:px-8 lg:pb-28 lg:pt-24">
          <div>
            <div className="overline mb-5 inline-flex items-center gap-2 border border-line bg-surface px-3 py-1.5">
              <Sparkles size={12} className="text-accentHover" /> From Sketch to Motion
            </div>
            <h1 className="display-title max-w-3xl text-5xl leading-[0.98] md:text-6xl lg:text-7xl">
              Hand-drawn storyboards,<br />
              <span className="text-accentHover">cinematic animatics.</span>
            </h1>
            <p className="mt-6 max-w-xl text-base leading-7 text-muted">
              KINEFRAME AI detects panels, analyzes cinematic intent, builds an editable integer-frame timeline, and renders a real FFmpeg animatic without replacing your original artwork.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Button asChild size="lg"><Link to="/register">Create your first animatic <ArrowRight size={16} /></Link></Button>
              <Button asChild variant="secondary" size="lg"><Link to="/app/projects" onClick={(event) => { event.preventDefault(); window.location.assign("/login"); }}>Explore the demo</Link></Button>
            </div>
            <div className="mt-10 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-muted">
              <span>JPG ? PNG ? WEBP ? PDF</span><span>MP4 ? WebM</span><span>No cloud key required</span>
            </div>
          </div>

          <div className="relative min-h-[420px]">
            <div className="absolute inset-x-8 top-8 h-72 border border-line bg-surface shadow-panel rotate-3" />
            <div className="absolute inset-x-4 top-14 h-72 border border-line bg-surface shadow-panel -rotate-2" />
            <div className="relative h-80 overflow-hidden border border-line bg-secondary shadow-glow">
              <div className="scanline absolute inset-0" />
              <div className="absolute inset-0 surface-grid opacity-50" />
              <div className="absolute inset-4 grid grid-cols-2 gap-3">
                {["Panel 01", "Panel 02", "Panel 03", "Panel 04"].map((label, index) => (
                  <div key={label} className="relative overflow-hidden border border-line bg-surface">
                    <svg viewBox="0 0 160 120" className="h-full w-full">
                      <rect width="160" height="120" fill="rgb(24 24 31)" />
                      <path d={index % 2 ? "M10 90 Q70 15 145 78" : "M8 72 Q75 10 150 42"} fill="none" stroke="rgb(167 139 250)" strokeWidth="3" />
                      <circle cx={index % 2 ? "52" : "104"} cy={index % 2 ? "56" : "70"} r={index % 2 ? "14" : "18"} fill="none" stroke="rgb(245 245 247)" strokeWidth="2" />
                      <path d="M18 100 H142" stroke="rgb(161 161 170)" strokeWidth="1.5" />
                    </svg>
                    <span className="absolute bottom-1 left-1 bg-black/60 px-1 font-mono text-[9px] text-muted">{label}</span>
                  </div>
                ))}
              </div>
              <div className="absolute bottom-3 left-1/2 h-1.5 w-32 -translate-x-1/2 bg-accent" />
              <div className="absolute inset-y-0 left-1/2 w-px animate-scan bg-cyan/60" />
            </div>
            <div className="relative mt-4 grid grid-cols-4 gap-2">
              {[0, 1, 2, 3].map((item) => <div key={item} className="h-14 border border-line bg-surface" />)}
            </div>
            <div className="absolute -bottom-5 right-5 border border-line bg-elevated px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted">24 fps ? integer frames</div>
          </div>
        </div>
      </section>

      <section id="workflow" className="mx-auto max-w-7xl px-5 py-20 lg:px-8">
        <div className="mb-10 max-w-2xl">
          <p className="overline mb-3">A real vertical slice</p>
          <h2 className="display-title text-3xl md:text-4xl">Sketch ? panels ? analysis ? timeline ? render.</h2>
        </div>
        <div className="grid gap-px border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
          {workflow.map((item, index) => {
            const Icon = item.icon;
            return (
              <div key={item.title} className="bg-surface p-5">
                <div className="mb-5 flex items-center justify-between">
                  <Icon size={19} className="text-accentHover" />
                  <span className="font-mono text-[10px] text-muted">0{index + 1}</span>
                </div>
                <h3 className="font-display font-semibold">{item.title}</h3>
                <p className="mt-2 text-sm leading-6 text-muted">{item.text}</p>
              </div>
            );
          })}
        </div>
      </section>

      <section id="features" className="border-y border-line bg-secondary/50 py-20">
        <div className="mx-auto max-w-7xl px-5 lg:px-8">
          <div className="mb-10 max-w-2xl">
            <p className="overline mb-3">Professional output, honest processing</p>
            <h2 className="display-title text-3xl md:text-4xl">Cinematic design. Editable result.</h2>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            {features.map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.title} className="flex gap-4 border border-line bg-surface p-5">
                  <Icon size={18} className="mt-0.5 shrink-0 text-cyan" />
                  <div><h3 className="font-display font-semibold">{item.title}</h3><p className="mt-1.5 text-sm leading-6 text-muted">{item.text}</p></div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <section id="privacy" className="mx-auto max-w-7xl px-5 py-20 lg:px-8">
        <div className="grid gap-8 border border-line bg-surface p-8 md:grid-cols-2 md:p-12">
          <div>
            <Frame size={20} className="mb-4 text-accentHover" />
            <h2 className="display-title text-3xl">Original artwork preservation.</h2>
          </div>
          <p className="text-sm leading-7 text-muted">
            Panels are extracted into separate assets. Camera motion, transitions, timing, and animation are stored separately. Original source files remain private, owned by you, and are never overwritten. Remote AI processing is optional and consent-gated; the CPU-compatible baseline needs no paid API key.
          </p>
        </div>
        <div className="mt-8 flex justify-center">
          <Button asChild size="lg"><Link to="/register">Start a new project <WandSparkles size={16} /></Link></Button>
        </div>
      </section>

      <footer className="border-t border-line px-5 py-8 text-xs text-muted lg:px-8">
        <div className="mx-auto flex max-w-7xl flex-col gap-2 sm:flex-row sm:justify-between">
          <span>KINEFRAME AI ? From Sketch to Motion</span><span>Your imagination. In motion.</span>
        </div>
      </footer>
    </div>
  );
}
