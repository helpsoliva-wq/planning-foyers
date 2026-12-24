import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, ArrowLeftRight, CalendarDays, CalendarPlus, CheckCircle2, ChevronDown, ChevronRight, ChevronUp, Info, Palmtree, ShieldCheck, UserMinus, UserPlus, UserRoundCheck, XCircle } from "lucide-react";
import { api } from "../api";
import { Badge, Bouton, Carte, Chargement, Panne } from "../components/ui";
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
  const [plus, setPlus] = useState(false);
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

  const regler = maison.peut_regler !== false;
  const nomMois = r ? r.nom : `${MOIS[cible[1] - 1]} ${cible[0]}`;
  // Une seule phrase pour dire où on en est.
  const phrase = !r ? `Le planning de ${nomMois} n'est pas encore fait.`
    : r.fautes ? `${r.nom} : ${r.fautes} faute${r.fautes > 1 ? "s" : ""} à corriger.`
      : `${r.nom} : tout est en règle${r.interim ? `, ${r.interim} case${r.interim > 1 ? "s" : ""} à commander en intérim` : ""}.`;
  const autres = [
    { k: "besoin", i: CalendarPlus, t: "Changer le nombre de personnes sur un poste", d: "Dates des parents, sortie, résident en famille." },
    { k: "rdv", i: UserRoundCheck, t: "Rendez-vous", d: "Un résident a un rendez-vous : le bon accompagnant ce jour-là." },
    { k: "echange", i: ArrowLeftRight, t: "Échanger deux personnes", d: "Deux personnes échangent un jour." },
  ];

  return (
    <>
      <div className="page-head">
        <div><h1>{maison.nom}</h1><div className="sub">{aujourdHui}</div></div>
      </div>
      <div className="row" style={{ marginBottom: 16 }}>
        {r && !r.fautes ? <ShieldCheck size={18} className="ok" /> : <AlertTriangle size={18} className={r ? "danger" : "muted"} />}
        <span className="strong" style={{ fontSize: 16, textTransform: "none" }}>{phrase.charAt(0).toUpperCase() + phrase.slice(1)}</span>
      </div>

      <div className="grid-3">
        <button className="card porte grand" onClick={() => nav(lienMois())}>
          <CalendarDays size={28} className="ok" />
          <h2>Mon planning</h2>
          <p className="muted">{r ? `Voir et changer le planning de ${nomMois}.` : `Faire le planning de ${nomMois}.`}</p>
        </button>
        <button className="card porte grand" onClick={() => nav(lienMois("absent"))} disabled={!r}>
          <UserMinus size={28} className="ok" />
          <h2>Quelqu'un est absent</h2>
          <p className="muted">{r ? "L'appli propose 3 façons de le remplacer." : "Faites d'abord le planning du mois."}</p>
        </button>
        {regler ? (
          <button className="card porte grand" onClick={() => nav(`/m/${maison.id}/equipe`)}>
            <UserPlus size={28} className="ok" />
            <h2>Ajouter ou enlever une personne ou un poste</h2>
            <p className="muted">{a.equipe} personnes, {a.postes} postes.</p>
          </button>
        ) : (
          <button className="card porte grand" onClick={() => nav(`/m/${maison.id}/suivi/${cible[0]}`)}>
            <Palmtree size={28} className="ok" />
            <h2>Poser des vacances</h2>
            <p className="muted">Du premier au dernier jour, même des mois à l'avance.</p>
          </button>
        )}
      </div>

      <div className="row mt-16">
        <Bouton variante="ghost" icone={plus ? <ChevronUp size={15} /> : <ChevronDown size={15} />} onClick={() => setPlus(!plus)}>{plus ? "Cacher" : "Plus"}</Bouton>
      </div>

      {plus && (<>
      <div className="grid-3 mt-8">
        {autres.map(({ k, i: I, t, d }) => (
          <button key={k} className="card porte" style={{ padding: 16 }} onClick={() => nav(lienMois(k))} disabled={!r}>
            <div className="row"><I size={18} className="ok" /><h3>{t}</h3></div>
            <p className="muted small">{d}</p>
          </button>
        ))}
      </div>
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
      </>)}
    </>
  );
}
