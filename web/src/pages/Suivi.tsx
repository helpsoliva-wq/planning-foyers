import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, ChevronLeft, ChevronRight, Palmtree } from "lucide-react";
import { api } from "../api";
import { Alerte, Barre, Bouton, Carte, Chargement, Panne } from "../components/ui";
import { useMaison } from "../contexte";
import { classes, hm } from "../util";
import { ListeVacances, ModaleVacances, type Periode } from "./planning/Vacances";

type MoisSuivi = { mois: number; minutes: number | null; du: number | null; etat: string | null; vacances: number; absences: number };
type PersSuivi = { id: number; nom: string; statut: string; taux: number; mois: MoisSuivi[]; fin_contrat: string | null; solde: number; quota?: number; fait?: number; volume?: number; base_tipee?: number; base_tipee_au?: string; rythme?: number | null; mois_travailles?: string };
type Suivi = { annee: number; personnes: PersSuivi[]; tendues: { mois: number; semaine: number; personnes: number }[]; mois: string[] };

export default function SuiviPage() {
  const { an } = useParams();
  const annee = Number(an);
  const { maison } = useMaison();
  const nav = useNavigate();
  const [s, setS] = useState<Suivi | null>(null);
  const [panne, setPanne] = useState("");
  const [periodes, setPeriodes] = useState<Periode[]>([]);
  const [poser, setPoser] = useState(false);
  const relire = useCallback(() => {
    setPanne("");
    api.get<Suivi>(`/maisons/${maison.id}/suivi/${annee}`).then(setS).catch((x) => setPanne((x as Error).message));
    api.get<Periode[]>(`/maisons/${maison.id}/vacances/${annee}`).then(setPeriodes).catch(() => setPeriodes([]));
  }, [maison.id, annee]);
  const charger = useCallback(() => { setS(null); relire(); }, [relire]);
  useEffect(charger, [charger]);
  if (panne) return <Panne message={panne} onReessayer={charger} />;
  if (!s) return <Chargement />;
  const fixes = s.personnes.filter((p) => p.statut === "fixe");
  const remp = s.personnes.filter((p) => p.statut === "remplacant");
  const ABR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  const abr = (m: string) => ABR[s.mois.indexOf(m)];

  return (
    <>
      <div className="page-head">
        <div>
          <div className="row">
            <button className="btn btn-ghost icon-btn" onClick={() => nav(`/m/${maison.id}/suivi/${annee - 1}`)}><ChevronLeft size={18} /></button>
            <h1>Suivi {annee}</h1>
            <button className="btn btn-ghost icon-btn" onClick={() => nav(`/m/${maison.id}/suivi/${annee + 1}`)}><ChevronRight size={18} /></button>
          </div>
          <div className="sub">Toute l'année d'un coup d'œil : heures par mois, vacances, quota des remplaçants, fins de contrat.</div>
        </div>
        <div className="grow" />
        <Bouton variante="primary" icone={<Palmtree size={15} />} onClick={() => setPoser(true)}>Poser des vacances</Bouton>
      </div>
      {s.tendues.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <Alerte type="warn">Semaines tendues : {s.tendues.map((t) => `${s.mois[t.mois - 1]} semaine ${t.semaine} (${t.personnes} personnes en vacances)`).join(" · ")}</Alerte>
        </div>
      )}
      <Carte titre={`Vacances ${annee}`} actions={<span className="muted small">Posées d'avance, l'appli en tient compte dans chaque planning.</span>} pad={false}>
        <ListeVacances maisonId={maison.id} periodes={periodes} onChange={relire} />
      </Carte>
      <div style={{ height: 16 }} />
      <Carte titre="Fixes : heures prévues par mois (et dû)" pad={false}>
        <div style={{ overflowX: "auto" }}>
          <table className="table suivi">
            <thead><tr><th>Personne</th>{s.mois.map((m, i) => <th key={m} style={{ textAlign: "center", cursor: "pointer" }} onClick={() => nav(`/m/${maison.id}/mois/${annee}/${i + 1}`)}>{abr(m)}</th>)}<th className="r">Solde tipee</th></tr></thead>
            <tbody>
              {fixes.map((p) => (
                <tr key={p.id}>
                  <td><div className="strong">{p.nom}</div><div className="tiny muted">{p.taux} %{p.fin_contrat ? ` · fin ${new Date(p.fin_contrat).toLocaleDateString("fr-CH")}` : ""}</div></td>
                  {p.mois.map((m) => (
                    <td key={m.mois} className={classes("m", m.etat === "valide" && "valide")} title={m.du !== null ? `dû ${hm(m.du)}` : undefined}>
                      {m.minutes !== null ? hm(m.minutes).replace(" h", "") : <span className="muted">·</span>}
                      {m.vacances > 0 && <span className="vac">{m.vacances} j vac.</span>}
                    </td>
                  ))}
                  <td className={classes("r num", Math.abs(p.solde) >= 20 * 60 && "warn")}>{hm(p.solde, true)}{Math.abs(p.solde) >= 20 * 60 && p.fin_contrat && <AlertTriangle size={12} style={{ marginLeft: 4 }} />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Carte>
      {remp.length > 0 && (
        <Carte titre="Remplaçants : 155 h × 12 = 1 860 h sur l'année" className="mt-16" pad={false}>
          <div style={{ overflowX: "auto" }}>
            <table className="table suivi">
              <thead><tr><th>Personne</th>{s.mois.map((m) => <th key={m} style={{ textAlign: "center" }}>{abr(m)}</th>)}<th style={{ width: 240 }}>Quota de l'année</th></tr></thead>
              <tbody>
                {remp.map((p) => {
                  const reste = (p.quota ?? 0) - (p.fait ?? 0);
                  return (
                    <tr key={p.id}>
                      <td><div className="strong">{p.nom}</div><div className="tiny muted">voulu {hm(p.volume ?? 0)} / mois{p.base_tipee ? ` · ${hm(p.base_tipee)} tipee à fin ${p.base_tipee_au}` : ""}</div></td>
                      {p.mois.map((m) => <td key={m.mois} className={classes("m", m.etat === "valide" && "valide")}>{m.minutes !== null ? hm(m.minutes).replace(" h", "") : <span className="muted">·</span>}{m.vacances > 0 && <span className="vac">{m.vacances} j vac.</span>}</td>)}
                      <td>
                        <Barre fraction={(p.fait ?? 0) / Math.max(1, p.quota ?? 1)} type={reste < 70 * 60 ? "danger" : reste < 200 * 60 ? "warn" : undefined} />
                        <div className="tiny mt-4 num">{hm(p.fait ?? 0)} sur {hm(p.quota ?? 0)} · <strong className={reste < 70 * 60 ? "danger" : undefined}>reste {hm(reste)}</strong></div>
                        {p.rythme !== undefined && p.rythme !== null && <div className="tiny muted">{p.mois_travailles} mois travaillés d'ici fin décembre : le quota permet {hm(p.rythme)} par mois</div>}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Carte>
      )}
      {poser && <ModaleVacances maisonId={maison.id} personnes={s.personnes.map((p) => ({ id: p.id, nom: p.nom }))} accompagnements={maison.postes.filter((p) => p.type === "accompagnement").map((p) => ({ id: p.id, symbole: p.symbole }))} onFermer={() => setPoser(false)} onFait={relire} />}
    </>
  );
}
