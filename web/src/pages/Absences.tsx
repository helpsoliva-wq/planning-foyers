import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api } from "../api";
import { Bouton, Carte, Chargement, Panne } from "../components/ui";
import { useMaison } from "../contexte";

type Vue = { annee: number; mois: string[]; personnes: { id: number; nom: string; statut: string; mois: number[]; total: number }[]; totaux: number[]; total: number; absents: number };

/** Les jours d'absence de l'année : un graphique par mois, puis le détail par personne. Jamais de motif. */
export default function AbsencesPage() {
  const { an } = useParams();
  const annee = Number(an);
  const { maison } = useMaison();
  const nav = useNavigate();
  const [v, setV] = useState<Vue | null>(null);
  const [panne, setPanne] = useState("");
  useEffect(() => {
    setV(null); setPanne("");
    api.get<Vue>(`/maisons/${maison.id}/absences/${annee}`).then(setV).catch((x) => setPanne((x as Error).message));
  }, [maison.id, annee]);
  if (panne) return <Panne message={panne} onReessayer={() => nav(0)} />;
  if (!v) return <Chargement texte="Lecture des absences…" />;
  const max = Math.max(1, ...v.totaux);
  const avec = v.personnes.filter((p) => p.total > 0);
  return (
    <div className="col gap-24">
      <div className="row">
        <div className="grow">
          <div className="row" style={{ gap: 6 }}>
            <button className="btn btn-ghost icon-btn" onClick={() => nav(`/m/${maison.id}/absences/${annee - 1}`)}><ChevronLeft size={18} /></button>
            <h1 style={{ margin: 0 }}>Absences {annee}</h1>
            <button className="btn btn-ghost icon-btn" onClick={() => nav(`/m/${maison.id}/absences/${annee + 1}`)}><ChevronRight size={18} /></button>
          </div>
          <div className="muted">Combien de jours d'absence, par mois et par personne. On ne note jamais pourquoi.</div>
        </div>
      </div>
      <Carte titre={v.total ? `${v.total} jour${v.total > 1 ? "s" : ""} d'absence dans l'année, pour ${v.absents} personne${v.absents > 1 ? "s" : ""}` : "Aucune absence notée cette année"}>
        <div className="card-body">
          <div style={{ display: "grid", gridTemplateColumns: "repeat(12, 1fr)", gap: 8, alignItems: "end", height: 180 }}>
            {v.totaux.map((n, k) => (
              <div key={k} className="col" style={{ alignItems: "center", justifyContent: "flex-end", height: "100%", gap: 4 }} title={`${v.mois[k]} : ${n} jour${n > 1 ? "s" : ""}`}>
                <span className="small strong">{n || ""}</span>
                <div style={{ width: "70%", height: `${(n / max) * 130}px`, minHeight: n ? 4 : 1, background: n ? "var(--primary)" : "var(--line, #e2e8f0)", borderRadius: 5 }} />
                <span className="tiny muted">{v.mois[k]}</span>
              </div>
            ))}
          </div>
        </div>
      </Carte>
      <Carte titre="Par personne">
        {avec.length === 0 ? <div className="card-body muted">Personne n'a été noté absent. Une absence se note avec « Quelqu'un est absent », sur le planning du mois.</div> : (
          <div style={{ overflowX: "auto" }}>
            <table className="table">
              <thead><tr><th>Personne</th>{v.mois.map((x) => <th key={x} className="num">{x}</th>)}<th className="num">Année</th></tr></thead>
              <tbody>
                {avec.map((p) => (
                  <tr key={p.id}>
                    <td><span className="strong">{p.nom}</span> <span className="muted small">{p.statut === "remplacant" ? "remplaçant" : "fixe"}</span></td>
                    {p.mois.map((n, k) => <td key={k} className="num">{n ? <span className="strong">{n}</span> : <span className="muted">·</span>}</td>)}
                    <td className="num strong">{p.total} j</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Carte>
      <div><Bouton onClick={() => nav(`/m/${maison.id}/mois/${annee}/1`)}>Voir le planning</Bouton></div>
    </div>
  );
}
