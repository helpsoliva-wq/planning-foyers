import { Navigate, useNavigate, useParams } from "react-router-dom";
import { Check, ClipboardList, Sparkles } from "lucide-react";
import { api } from "../api";
import { Alerte, useToast } from "../components/ui";
import { classes } from "../util";
import { useApp, useMaison } from "../contexte";
import type { Maison } from "../types";
import Coller from "./Coller";
import { EtapeMaison } from "./EtapeMaison";
import EtapePostes from "./EtapePostes";
import EtapeEquipe from "./EtapeEquipe";
import EtapeRegles from "./EtapeRegles";

const ETAPES = [
  { t: "La maison", d: "1 minute" },
  { t: "Les postes", d: "4 minutes" },
  { t: "L'équipe", d: "6 minutes" },
  { t: "Les règles", d: "1 minute" },
];
export const A_VERIFIER = "Horaire à vérifier";

export default function Questionnaire() {
  const { etape } = useParams();
  const coller = etape === "coller";
  const n = coller ? 0 : Math.min(5, Math.max(0, Number(etape) || 0));
  const { maison, setMaison } = useMaison();
  const { recharger } = useApp();
  const nav = useNavigate();
  const toast = useToast();
  const [pa, pm] = (maison.premier_mois || "").split("-").map(Number);
  const versLeMois = `/m/${maison.id}/mois/${pa}/${pm}`;

  async function aller(k: number) {
    if (k > maison.questionnaire_etape) {
      const m = await api.put<Maison>(`/maisons/${maison.id}`, { questionnaire_etape: k });
      setMaison(m);
      recharger();
    }
    nav(k >= 5 ? versLeMois : `/m/${maison.id}/questionnaire/${k}`);
  }

  if (n >= 5) return <Navigate to={versLeMois} replace />;
  const depuisUnCollage = maison.postes.some((p) => p.description === A_VERIFIER);
  return (
    <div style={{ maxWidth: 1180 }}>
      <div className="page-head">
        <div>
          <h1>Mise en route de {maison.nom}</h1>
          <div className="sub">{coller ? "Collez votre planning, l'appli y lit votre équipe et vos postes." : n === 0 ? "Une seule fois. Choisissez par où commencer." : "Une seule fois, moins de 15 minutes. Les valeurs proposées conviennent à la plupart des maisons."}</div>
        </div>
      </div>
      {n === 0 && !coller && (
        <div className="grid-2" style={{ maxWidth: 860 }}>
          <button className="card porte" onClick={() => nav(`/m/${maison.id}/questionnaire/coller`)}>
            <ClipboardList size={22} className="warn" />
            <h2>J'ai déjà mon planning</h2>
            <p className="muted">Collez-le : l'appli y trouve votre équipe et vos postes toute seule. Il vous reste à vérifier les horaires et les taux. Ensuite elle contrôle la CCT et vous aide pour chaque modification.</p>
          </button>
          <button className="card porte" onClick={() => aller(1)}>
            <Sparkles size={22} className="ok" />
            <h2>Créer mon planning</h2>
            <p className="muted">Vous donnez vos postes, votre équipe et vos règles en 4 petites étapes. Ensuite l'appli construit le mois en un clic, en respectant la CCT.</p>
          </button>
        </div>
      )}
      {coller && (
        <Coller onRetour={() => nav(`/m/${maison.id}/questionnaire/0`)} onFait={(r) => {
          setMaison(r.maison);
          recharger();
          toast(`${r.personnes} personnes et ${r.cases} cases reprises. Vérifiez maintenant la maison, puis les horaires.`);
          nav(`/m/${maison.id}/questionnaire/1`);
        }} />
      )}
      {n >= 1 && (
        <div className="etapes">
          {ETAPES.map((e, i) => (
            <button key={e.t} className={classes("etape", i + 1 === n && "on", i + 1 < n && "fait")}
              onClick={() => i + 1 <= maison.questionnaire_etape && nav(`/m/${maison.id}/questionnaire/${i + 1}`)}>
              <span className="rond">{i + 1 < n ? <Check size={14} /> : i + 1}</span>
              <span><div className="t">{e.t}</div><div className="d">{e.d}</div></span>
            </button>
          ))}
        </div>
      )}
      {n === 2 && depuisUnCollage && <div style={{ marginBottom: 16 }}><Alerte type="warn">Vos postes viennent de votre planning. L'appli ne peut pas deviner leurs horaires : mettez le début, la fin et la pause de chacun. Le nombre de personnes par jour est repris de votre planning.</Alerte></div>}
      {n === 3 && depuisUnCollage && <div style={{ marginBottom: 16 }}><Alerte type="info">Votre équipe vient de votre planning. Vérifiez pour chacun : fixe ou remplaçant, et son taux.</Alerte></div>}
      {n === 1 && <EtapeMaison onSuivant={() => aller(2)} />}
      {n === 2 && <EtapePostes onSuivant={() => aller(3)} onRetour={() => nav(`/m/${maison.id}/questionnaire/1`)} />}
      {n === 3 && <EtapeEquipe onSuivant={() => aller(4)} onRetour={() => nav(`/m/${maison.id}/questionnaire/2`)} />}
      {n === 4 && <EtapeRegles onSuivant={() => aller(5)} onRetour={() => nav(`/m/${maison.id}/questionnaire/3`)} />}
    </div>
  );
}
