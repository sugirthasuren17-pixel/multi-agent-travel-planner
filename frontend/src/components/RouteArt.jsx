import { motion } from "framer-motion";

const STOPS = [
  [40, 420],
  [380, 200],
  [760, 90],
];

export default function RouteArt() {
  return (
    <svg
      viewBox="0 0 800 500"
      preserveAspectRatio="xMidYMid slice"
      className="pointer-events-none absolute inset-0 h-full w-full opacity-50"
      fill="none"
      aria-hidden="true"
    >
      <motion.path
        d="M 40 420 C 200 360, 220 140, 380 200 S 600 380, 760 90"
        stroke="#ffb347"
        strokeWidth="1.5"
        strokeLinecap="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 3.5, ease: "easeInOut" }}
      />
      {STOPS.map(([cx, cy], i) => (
        <motion.circle
          key={i}
          cx={cx}
          cy={cy}
          r="6"
          fill="#ffb347"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.4 + i * 1.5 }}
        />
      ))}
    </svg>
  );
}