/**
 * Ambient spatial field behind every screen: slow drifting light, a perspective grid floor and fine grain.
 * Pure CSS (no JS per frame); disabled motion under prefers-reduced-motion via globals.css.
 */
export function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden bg-void">
      <style>{`
        @keyframes te-drift-a { 0%,100% { transform: translate3d(-8%, -6%, 0) scale(1); } 50% { transform: translate3d(6%, 4%, 0) scale(1.12); } }
        @keyframes te-drift-b { 0%,100% { transform: translate3d(10%, 8%, 0) scale(1.05); } 50% { transform: translate3d(-4%, -6%, 0) scale(0.95); } }
        @keyframes te-drift-c { 0%,100% { transform: translate3d(0, 10%, 0) scale(1); } 50% { transform: translate3d(-10%, -2%, 0) scale(1.15); } }
      `}</style>
      <div
        className="absolute -left-[15%] -top-[25%] h-[70vmax] w-[70vmax] rounded-full opacity-[0.16] blur-[110px]"
        style={{ background: "radial-gradient(circle, rgb(var(--accent)) 0%, transparent 60%)", animation: "te-drift-a 32s ease-in-out infinite" }}
      />
      <div
        className="absolute -right-[20%] top-[5%] h-[65vmax] w-[65vmax] rounded-full opacity-[0.18] blur-[120px]"
        style={{ background: "radial-gradient(circle, rgb(var(--accent-2)) 0%, transparent 60%)", animation: "te-drift-b 38s ease-in-out infinite" }}
      />
      <div
        className="absolute bottom-[-35%] left-[25%] h-[60vmax] w-[60vmax] rounded-full opacity-[0.10] blur-[120px]"
        style={{ background: "radial-gradient(circle, rgb(var(--ok)) 0%, transparent 60%)", animation: "te-drift-c 44s ease-in-out infinite" }}
      />
      {/* perspective grid floor */}
      <div className="absolute inset-x-0 bottom-0 h-[55vh] [perspective:600px]">
        <div
          className="absolute inset-x-[-50%] bottom-[-10%] h-[140%] origin-bottom opacity-[0.22] [transform:rotateX(62deg)]"
          style={{
            backgroundImage:
              "linear-gradient(rgb(var(--line) / 0.22) 1px, transparent 1px), linear-gradient(90deg, rgb(var(--line) / 0.22) 1px, transparent 1px)",
            backgroundSize: "56px 56px",
            maskImage: "linear-gradient(to top, black 0%, transparent 85%)",
            WebkitMaskImage: "linear-gradient(to top, black 0%, transparent 85%)",
          }}
        />
      </div>
      {/* vignette + grain */}
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_40%,rgb(var(--void))_100%)]" />
      <div
        className="absolute inset-0 opacity-[0.035] mix-blend-overlay"
        style={{
          backgroundImage:
            "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E\")",
        }}
      />
    </div>
  );
}
