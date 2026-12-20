import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, ArrowLeftRight, CalendarPlus, CheckCircle2, ChevronRight, ClipboardCheck, Info, ShieldCheck, UserMinus, UserRoundCheck, XCircle } from "lucide-react";
import { api } from "../api";
import { Badge, Carte, Chargement, Panne } from "../components/ui";
import { useMaison } from "../contexte";
import type { Faute } from "../types";
import { MOIS, moisSuivant } from "../util";

type Accueil = {
  resume: { annee: number; mois: number; nom: string; etat: string; fautes: number; interim: number; alertes: Faute[]; date_limite: string } | null;
  mois: { annee: number; mois: number; nom: string; etat: string; a_un_plan: boolean }[];
  premier_mois: { annee: number; mois: number };
  equipe: number;
  postes: number;
};

export default function Accueil() {
  const { maison } = useMaison();
  const nav = useNavigate();
  const [a, setA] = useState<Accueil | null>(null);
  const [panne, setPanne] = useState("");
  const charger = useCallback(() => {
    setPanne("");
    api.get<Accueil>(`/maisons/${maison.id}/accueil`).then(setA).catch((x) => setPanne((x as Error).message));
  }, [maison.id]);
  useEffect(charger, [charger]);
  if (panne) return <Panne message={panne} onReessayer={charger} />;
  if (!a) return <Chargement />;
  const r = a.resume;
  const cible = r ? [r.annee, r.mois] : [a.premier_mois.annee, a.premier_mois.mois];
  const lienMois = (action?: string) => `/m/${maison.id}/mois/${cible[0]}/${cible[1]}${action ? `?action=${action}` : ""}`;
  const jour = new Date().toLocaleDateString("fr-CH", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const aujourdHui = jour.charAt(0).toUpperCase() + jour.slice(1);
  const prochains = Array.from({ length: 4 }, (_, i) => moisSuivant(cible[0], cible[1], i));

  return (
    <>
      <div className="page-head">
        <div><h1>{maison.nom}</h1><div className="sub">{aujourdHui}</div></div>
      </div>
      <div className="grid-4">
        <div className="card kpi">
          <div className="l"><ShieldCheck size={14} />Contrôle CCT {r ? `· ${r.nom}` : ""}</div>
          {r ? <div className="v" style={{ color: r.fautes ? "var(--danger)" : "var(--ok)" }}>{r.fautes ? `${r.fautes} faute${r.fautes > 1 ? "s" : ""}` : "0 faute"}</div> : <div className="v muted">—</div>}
        </div>
        <div className="card kpi">
          <div className="l"><AlertTriangle size={14} />Intérim à commander</div>
          <div className="v">{r ? `${r.interim} case${r.interim > 1 ? "s" : ""}` : "—"}</div>
        </div>
        <div className="card kpi">
          <div className="l"><ClipboardCheck size={14} />État du mois</div>
          <div className="v" style={{ fontSize: 20, marginTop: 6 }}>{r ? (r.etat === "valide" ? <Badge type="ok">Validé</Badge> : <Badge type="warn">Brouillon</Badge>) : <Badge>Pas encore créé</Badge>}</div>
        </div>
        <div className="card kpi">
          <div className="l"><UserRoundCheck size={14} />L'équipe</div>
          <div className="v">{a.equipe} <span className="muted" style={{ fontSize: 14, fontWeight: 500 }}>personnes · {a.postes} postes</span></div>
        </div>
      </div>

      <Carte titre="Ce qui change" className="mt-16">
        <div className="grid-4">
          {[
            { k: "absent", i: UserMinus, t: "Quelqu'un est absent", d: "L'appli propose 3 façons de le remplacer." },
            { k: "besoin", i: CalendarPlus, t: "Plus ou moins de monde un jour", d: "Dates des parents, sortie, résident en famille." },
            { k: "presence", i: UserRoundCheck, t: "Quelqu'un doit être là", d: "Un rendez-vous, un colloque : la bonne personne ce jour-là." },
            { k: "echange", i: ArrowLeftRight, t: "Échanger deux personnes", d: "Deux personnes échangent un jour." },
          ].map(({ k, i: I, t, d }) => (
            <button key={k} className="card porte" style={{ padding: 16 }} onClick={() => nav(lienMois(k))} disabled={!r}>
              <div className="row"><I size={18} className="ok" /><h3>{t}</h3></div>
              <p className="muted small">{d}</p>
            </button>
          ))}
        </div>
        {!r && <p className="muted small mt-12">Créez d'abord le planning d'un mois pour pouvoir le modifier.</p>}
      </Carte>

      <div className="grid-2 mt-16" style={{ alignItems: "start" }}>
        <Carte titre="À regarder" pad={false}>
          {!r || r.alertes.length === 0 ? (
            <div className="vide"><CheckCircle2 size={22} /><div className="mt-8">Rien à signaler.</div></div>
          ) : (
            <table className="table"><tbody>
              {r.alertes.map((x, i) => (
                <tr key={i}><td style={{ width: 28 }}>{x.code === "REMARQUE" ? <Info size={15} className="muted" /> : x.code.startsWith("L") || x.code.startsWith("M3") ? <XCircle size={15} className="danger" /> : <AlertTriangle size={15} className="warn" />}</td><td>{x.texte}</td></tr>
              ))}
            </tbody></table>
          )}
          {r && <div className="card-body muted small" style={{ borderTop: "1px solid var(--line)" }}>Date limite pour communiquer {r.nom} (2 semaines avant, CCT 3.11 al. 6) : <strong>{new Date(r.date_limite + "T12:00").toLocaleDateString("fr-CH", { day: "numeric", month: "long" })}</strong>.</div>}
        </Carte>
        <Carte titre="Les mois" pad={false}>
          <table className="table"><tbody>
            {prochains.map(([an, mo]) => {
              const x = a.mois.find((m) => m.annee === an && m.mois === mo);
              return (
                <tr key={`${an}-${mo}`} style={{ cursor: "pointer" }} onClick={() => nav(`/m/${maison.id}/mois/${an}/${mo}`)}>
                  <td className="strong" style={{ textTransform: "capitalize" }}>{MOIS[mo - 1]} {an}</td>
                  <td>{!x || !x.a_un_plan ? <Badge>À créer</Badge> : x.etat === "valide" ? <Badge type="ok">Validé</Badge> : <Badge type="warn">Brouillon</Badge>}</td>
                  <td className="r"><ChevronRight size={16} className="muted" /></td>
                </tr>
              );
            })}
          </tbody></table>
        </Carte>
      </div>
    </>
  );
}
