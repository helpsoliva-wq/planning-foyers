export const JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];
export const JOURS_COURTS = ["Lu", "Ma", "Me", "Je", "Ve", "Sa", "Di"];
export const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];

/** 750 → « 12,5 h ». Les minutes restent la vérité, l'affichage arrondit au centième. */
export function hm(minutes: number | null | undefined, signe = false): string {
  if (minutes === null || minutes === undefined) return "—";
  const s = signe && minutes > 0 ? "+" : minutes < 0 ? "−" : "";
  const v = Math.abs(minutes) / 60;
  const t = Math.abs(v * 10 - Math.round(v * 10)) < 1e-9 ? v.toFixed(1) : v.toFixed(2).replace(/0$/, "");
  const [ent, dec] = t.split(".");
  return `${s}${ent.replace(/\B(?=(\d{3})+(?!\d))/g, "\u202f")},${dec} h`;
}

/** 465 → « 07:45 » ; une heure du lendemain (> 1440) s'écrit avec « (+1) » si demandé. */
export function heure(minutes: number, lendemain = false): string {
  const m = ((minutes % 1440) + 1440) % 1440;
  const t = `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  return lendemain && minutes >= 1440 ? `${t} (+1)` : t;
}

export function versMinutes(t: string): number | null {
  const m = /^(\d{1,2})[:h.]?(\d{2})?$/.exec(t.trim());
  if (!m) return null;
  const h = Number(m[1]);
  const mi = Number(m[2] || 0);
  if (h > 24 || mi > 59) return null;
  return h * 60 + mi;
}

/** « 12,5 » ou « 12:30 » → minutes ; vide → null. */
export function heuresVersMinutes(t: string): number | null {
  const s = t.trim().replace(",", ".");
  if (!s) return null;
  if (s.includes(":")) {
    const neg = s.startsWith("-");
    const [h, m] = s.replace("-", "").split(":");
    const v = Number(h) * 60 + Number(m || 0);
    return Number.isFinite(v) ? (neg ? -v : v) : null;
  }
  const v = Number(s);
  return Number.isFinite(v) ? Math.round(v * 60) : null;
}

export function enHeures(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return "";
  const v = minutes / 60;
  return (Math.round(v * 100) / 100).toString().replace(".", ",");
}

export function couleurTexte(hex: string): { background: string; color: string } {
  return { background: `${hex}1f`, color: hex };
}

export function classes(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(" ");
}

export function dateLongue(an: number, mois: number, jour: number): string {
  const js = (new Date(an, mois - 1, jour).getDay() + 6) % 7;
  return `${JOURS[js]} ${jour} ${MOIS[mois - 1]}`;
}

export function moisSuivant(an: number, mo: number, d = 1): [number, number] {
  const t = an * 12 + (mo - 1) + d;
  return [Math.floor(t / 12), (t % 12) + 1];
}

export function copier(texte: string) {
  return navigator.clipboard?.writeText(texte);
}
