/**
 * The faint graph behind the auth card.
 *
 * The product's subject is a citation graph, so the backdrop is one rather than
 * a generic glow: nodes of varying weight joined by hairlines, drifting slowly
 * enough that you notice it only if you wait. DESIGN.md rules out coloured
 * glows and gradient ornaments, so the depth here comes from opacity alone.
 *
 * Positions are fixed rather than generated. A random layout differs between
 * the server and client render and React replaces the markup on hydration.
 */

const NODES = [
  { x: 8, y: 18, r: 2.5, delay: 0 },
  { x: 22, y: 9, r: 1.5, delay: 1.6 },
  { x: 17, y: 34, r: 1.5, delay: 3.1 },
  { x: 31, y: 26, r: 3.5, delay: 0.8 },
  { x: 12, y: 54, r: 1.5, delay: 2.3 },
  { x: 28, y: 63, r: 2.5, delay: 4.2 },
  { x: 6, y: 78, r: 1.5, delay: 1.1 },
  { x: 24, y: 88, r: 2.5, delay: 3.6 },
  { x: 76, y: 12, r: 2.5, delay: 2.8 },
  { x: 90, y: 22, r: 1.5, delay: 0.4 },
  { x: 69, y: 31, r: 3.5, delay: 4.7 },
  { x: 84, y: 44, r: 1.5, delay: 1.9 },
  { x: 94, y: 58, r: 2.5, delay: 3.3 },
  { x: 72, y: 68, r: 1.5, delay: 0.6 },
  { x: 88, y: 81, r: 2.5, delay: 2.1 },
  { x: 78, y: 93, r: 1.5, delay: 4.4 },
] as const

/** Index pairs, kept sparse: a dense mesh reads as noise rather than structure. */
const EDGES = [
  [0, 1], [0, 3], [1, 3], [2, 3], [2, 4], [3, 5],
  [4, 6], [5, 7], [6, 7],
  [8, 9], [8, 10], [9, 11], [10, 11], [10, 13],
  [11, 12], [12, 14], [13, 14], [14, 15],
] as const

export function EvidenceLattice() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 overflow-hidden select-none"
    >
      <svg
        className="lattice h-full w-full"
        viewBox="0 0 100 100"
        preserveAspectRatio="xMidYMid slice"
        fill="none"
      >
        <g stroke="currentColor" className="text-ink" strokeWidth="0.12" opacity="0.14">
          {EDGES.map(([from, to]) => (
            <line
              key={`${from}-${to}`}
              x1={NODES[from].x}
              y1={NODES[from].y}
              x2={NODES[to].x}
              y2={NODES[to].y}
            />
          ))}
        </g>
        <g fill="currentColor" className="text-ink">
          {NODES.map((node) => (
            <circle
              key={`${node.x}-${node.y}`}
              cx={node.x}
              cy={node.y}
              r={node.r / 10}
              opacity="0.26"
              className="lattice-node"
              style={{ animationDelay: `${node.delay}s` }}
            />
          ))}
        </g>
      </svg>

      {/* The card sits in the middle, so the graph is cleared from under it.
          A backdrop competing with the form is decoration, not atmosphere. */}
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_44%_40%_at_50%_50%,var(--color-paper)_38%,transparent_100%)]" />
    </div>
  )
}
