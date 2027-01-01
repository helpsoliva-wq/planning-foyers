import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, X, XCircle } from "lucide-react";
import { classes } from "../util";

export function Bouton({ variante, taille, chargement, icone, children, className, ...p }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variante?: "primary" | "ghost" | "danger"; taille?: "sm" | "lg"; chargement?: boolean; icone?: ReactNode }) {
  return (
    <button {...p} disabled={p.disabled || chargement}
      className={classes("btn", variante && `btn-${variante}`, taille && `btn-${taille}`, className)}>
      {chargement ? <Loader2 size={15} className="spin" /> : icone}
      {children}
    </button>
  );
}

export function Carte({ titre, actions, children, className, pad = true }: { titre?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <div className={classes("card", className)}>
      {titre && <div className="card-head"><h3>{titre}</h3><div className="right row">{actions}</div></div>}
      <div className={pad ? "card-body" : ""}>{children}</div>
    </div>
  );
}

export function Champ({ label, aide, children }: { label: ReactNode; aide?: ReactNode; children: ReactNode }) {
  return (
    <div className="field">
      <label>{label}</label>
      {children}
      {aide && <div className="aide">{aide}</div>}
    </div>
  );
}

export function Alerte({ type, children }: { type: "danger" | "warn" | "info" | "ok"; children: ReactNode }) {
  const I = { danger: XCircle, warn: AlertTriangle, info: Info, ok: CheckCircle2 }[type];
  return <div className={`alerte alerte-${type}`}><I size={16} /><div>{children}</div></div>;
}

export function Badge({ type = "neutre", children }: { type?: "ok" | "danger" | "warn" | "info" | "neutre"; children: ReactNode }) {
  return <span className={`badge badge-${type}`}>{children}</span>;
}

export function Modale({ titre, sous, onFermer, children, pied, large }: { titre: ReactNode; sous?: ReactNode; onFermer: () => void; children: ReactNode; pied?: ReactNode; large?: boolean }) {
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === "Escape" && onFermer();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onFermer]);
  return (
    <div className="modal-fond" onMouseDown={(e) => e.target === e.currentTarget && onFermer()}>
      <div className={classes("modal", large && "large")} role="dialog" aria-modal="true">
        <div className="modal-head">
          <div className="grow"><h2>{titre}</h2>{sous && <div className="muted small mt-4">{sous}</div>}</div>
          <button className="btn btn-ghost icon-btn" onClick={onFermer} aria-label="Fermer"><X size={18} /></button>
        </div>
        <div className="modal-body">{children}</div>
        {pied && <div className="modal-pied">{pied}</div>}
      </div>
    </div>
  );
}

/** Quand une page n'a pas pu se charger : on le dit, et on propose de réessayer (jamais de roue sans fin). */
export function Panne({ message, onReessayer }: { message: string; onReessayer: () => void }) {
  return (
    <div className="vide">
      <AlertTriangle size={22} />
      <div className="mt-8">{message}</div>
      <div className="mt-12"><Bouton onClick={onReessayer}>Réessayer</Bouton></div>
    </div>
  );
}

export function Chargement({ texte = "Chargement…" }: { texte?: string }) {
  return <div className="vide"><Loader2 size={22} className="spin" /><div className="mt-8">{texte}</div></div>;
}

type Toast = { id: number; texte: string; erreur?: boolean };
const ToastCtx = createContext<(texte: string, erreur?: boolean) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [liste, setListe] = useState<Toast[]>([]);
  const montrer = useCallback((texte: string, erreur?: boolean) => {
    const id = Date.now() + Math.random();
    setListe((l) => [...l, { id, texte, erreur }]);
    setTimeout(() => setListe((l) => l.filter((t) => t.id !== id)), erreur ? 7000 : 3800);
  }, []);
  return (
    <ToastCtx.Provider value={montrer}>
      {children}
      <div className="toasts">
        {liste.map((t) => (
          <div key={t.id} className={classes("toast", t.erreur && "erreur")}>
            {t.erreur ? <XCircle size={16} /> : <CheckCircle2 size={16} />}<span>{t.texte}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

export function Segment<T extends string | number>({ valeur, options, onChange }: { valeur: T; options: { v: T; l: ReactNode }[]; onChange: (v: T) => void }) {
  return (
    <div className="seg">
      {options.map((o) => <button type="button" key={String(o.v)} className={o.v === valeur ? "on" : ""} onClick={() => onChange(o.v)}>{o.l}</button>)}
    </div>
  );
}

export function ChampHeure({ minutes, onChange, className }: { minutes: number; onChange: (m: number) => void; className?: string }) {
  const texte = (m: number) => { const x = ((m % 1440) + 1440) % 1440; return `${String(Math.floor(x / 60)).padStart(2, "0")}:${String(x % 60).padStart(2, "0")}`; };
  const [v, setV] = useState(texte(minutes));
  useEffect(() => setV(texte(minutes)), [minutes]);
  const valider = () => {
    const m = /^(\d{1,2})\s*[:h.]?\s*(\d{2})?$/.exec(v.trim());
    if (m && Number(m[1]) <= 24 && Number(m[2] || 0) < 60) onChange((Number(m[1]) % 24) * 60 + Number(m[2] || 0));
    else setV(texte(minutes));
  };
  return <input className={classes("input input-sm num", className)} style={{ width: 66, textAlign: "center" }} value={v} placeholder="hh:mm" inputMode="numeric"
    onChange={(e) => setV(e.target.value)} onBlur={valider} onKeyDown={(e) => e.key === "Enter" && valider()} />;
}

export function Barre({ fraction, type }: { fraction: number; type?: "warn" | "danger" }) {
  return <div className={classes("barre", type)}><div style={{ width: `${Math.max(0, Math.min(1, fraction)) * 100}%` }} /></div>;
}
