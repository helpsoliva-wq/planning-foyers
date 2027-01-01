/** Le logo de BDM : la grille du planning, avec trois cases allumées. */
export function Logo({ taille = 30 }: { taille?: number }) {
  return (
    <svg width={taille} height={taille} viewBox="0 0 64 64" role="img" aria-label="BDM" style={{ flex: "none", display: "block" }}>
      <rect width="64" height="64" rx="15" fill="#134e4a" />
      <g fill="#2a7a72">
        <rect x="13" y="13" width="11" height="11" rx="3" /><rect x="26.5" y="13" width="11" height="11" rx="3" />
        <rect x="13" y="26.5" width="11" height="11" rx="3" /><rect x="40" y="26.5" width="11" height="11" rx="3" />
        <rect x="26.5" y="40" width="11" height="11" rx="3" /><rect x="40" y="40" width="11" height="11" rx="3" />
      </g>
      <g fill="#5eead4">
        <rect x="40" y="13" width="11" height="11" rx="3" /><rect x="26.5" y="26.5" width="11" height="11" rx="3" /><rect x="13" y="40" width="11" height="11" rx="3" />
      </g>
    </svg>
  );
}
