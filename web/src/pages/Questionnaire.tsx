import { useNavigate, useParams } from "react-router-dom";
import { Check, ClipboardList, Sparkles } from "lucide-react";
import { api } from "../api";
import { classes } from "../util";
import { useApp, useMaison } from "../contexte";
import type { Maison } from "../types";
import { EtapeMaison } from "./EtapeMaison";
import EtapePostes from "./EtapePostes";
import EtapeEquipe from "./EtapeEquipe";
import EtapeRegles from "./EtapeRegles";

const ETAPES = [
  { t: "La maison", d: "1 minute" },
  { t: "Les postes", d: "4 minutes" },
  { t: "L'équipe", d: "6 minutes" },
  { t: "Les règles", d: "3 minutes" },
  { t: "C'est parti", d: "" },
];

export default function Questionnaire() {
  const { etape } = useParams();
  const n = Math.min(5, Math.max(1, Number(etape) || 1));
  const { maison, setMaison } = useMaison();
  const { recharger } = useApp();
  const nav = useNavigate();

  async function aller(k: number) {
    if (k > maison.questionnaire_etape) {
      const m = await api.put<Maison>(`/maisons/${maison.id}`, { questionnaire_etape: k });
      setMaison(m);
      recharger();
    }
    nav(`/m/${maison.id}/questionnaire/${k}`);
  }

  const [pa, pm] = (maison.premier_mois || "").split("-").map(Number);
  return (
    <div style={{ maxWidth: 1180 }}>
      <div className="page-head">
        <div><h1>Mise en route de {maison.nom}</h1><div className="sub">Une seule fois, moins de 15 minutes. Les valeurs proposées conviennent à la plupart des maisons.</div></div>
      </div>
      <div className="etapes">
        {ETAPES.map((e, i) => (
          <button key={e.t} className={classes("etape", i + 1 === n && "on", i + 1 < n && "fait")}
            onClick={() => i + 1 <= maison.questionnaire_etape && nav(`/m/${maison.id}/questionnaire/${i + 1}`)}>
            <span className="rond">{i + 1 < n ? <Check size={14} /> : i + 1}</span>
            <span><div className="t">{e.t}</div><div className="d">{e.d}</div></span>
          </button>
        ))}
      </div>
      {n === 1 && <EtapeMaison onSuivant={() => aller(2)} />}
      {n === 2 && <EtapePostes onSuivant={() => aller(3)} onRetour={() => nav(`/m/${maison.id}/questionnaire/1`)} />}
      {n === 3 && <EtapeEquipe onSuivant={() => aller(4)} onRetour={() => nav(`/m/${maison.id}/questionnaire/2`)} />}
      {n === 4 && <EtapeRegles onSuivant={() => aller(5)} onRetour={() => nav(`/m/${maison.id}/questionnaire/3`)} />}
      {n === 5 && (
        <div className="grid-2" style={{ maxWidth: 860 }}>
          <button className="card porte" onClick={async () => { await aller(5); nav(`/m/${maison.id}/mois/${pa}/${pm}`); }}>
            <Sparkles size={22} className="ok" />
            <h2>Créer mon planning</h2>
            <p className="muted">L'appli construit le mois : vous entrez les vacances et ce qui est connu, puis un clic. Elle respecte la CCT et vos règles.</p>
          </button>
          <button className="card porte" onClick={async () => {
            await aller(5);
            nav(`/m/${maison.id}/mois/${pa}/${pm}?saisie=1`);
          }}>
            <ClipboardList size={22} className="warn" />
            <h2>J'ai déjà mon planning</h2>
            <p className="muted">Recopiez votre planning une fois dans une grille rapide. L'appli le contrôle tout de suite, puis sert pour les modifications et le suivi.</p>
          </button>
        </div>
      )}
    </div>
  );
}
