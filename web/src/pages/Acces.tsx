import { useEffect, useState } from "react";
import { Copy, Link2 } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Carte, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import { copier } from "../util";

type Vue = {
  personnes: { id: number; nom: string; email: string; peut_regler: boolean; moi: boolean }[];
  invitations: { id: number; expire_le: string }[];
  chemin?: string;
};

/** Qui a accès à la maison, et le lien à envoyer à la personne qui fera le planning. */
export default function Acces() {
  const { maison } = useMaison();
  const toast = useToast();
  const [v, setV] = useState<Vue | null>(null);
  const [lien, setLien] = useState("");
  const [charge, setCharge] = useState(false);
  const base = `/maisons/${maison.id}`;
  useEffect(() => { api.get<Vue>(`${base}/acces`).then(setV).catch(() => setV(null)); }, [base]);
  if (!v) return null;
  const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);

  async function creer() {
    setCharge(true);
    try {
      const r = await api.post<Vue>(`${base}/invitations`);
      setV(r);
      setLien(window.location.origin + (r.chemin ?? ""));
    } catch (x) { toast((x as Error).message, true); }
    setCharge(false);
  }
  const jour = (iso: string) => new Date(iso + "T12:00:00").toLocaleDateString("fr-CH", { day: "numeric", month: "long" });

  return (
    <Carte titre="Qui a accès à cette maison" pad={false}>
      <table className="table">
        <tbody>
          {v.personnes.map((p) => (
            <tr key={p.id}>
              <td><span className="strong">{p.nom}</span>{p.moi && <span className="muted small"> (vous)</span>}<div className="tiny muted">{p.email}</div></td>
              <td>{p.peut_regler ? "Règle la maison et fait le planning" : "Fait le planning, sans toucher aux réglages"}</td>
              <td className="r">{!p.peut_regler && <Bouton taille="sm" onClick={async () => setV(await api.del<Vue>(`${base}/acces/${p.id}`))}>Retirer l'accès</Bouton>}</td>
            </tr>
          ))}
          {v.invitations.map((i) => (
            <tr key={`i${i.id}`}>
              <td className="muted">Lien envoyé, pas encore utilisé</td>
              <td className="muted">valable jusqu'au {jour(i.expire_le)}</td>
              <td className="r"><Bouton taille="sm" onClick={async () => { setV(await api.del<Vue>(`${base}/invitations/${i.id}`)); setLien(""); }}>Annuler le lien</Bouton></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="card-body col gap-12" style={{ borderTop: "1px solid var(--line)" }}>
        <p className="muted">Vous seul·e réglez la maison. Pour la personne qui fera le planning : créez un lien et envoyez-le-lui. Elle choisit son mot de passe et arrive directement dans cette maison, déjà remplie. Elle peut faire et modifier le planning, pas changer l'équipe, les postes ni les règles.</p>
        {lien && (
          <div className="col gap-8">
            <div className="row">
              <input className="input grow" readOnly value={lien} onFocus={(e) => e.target.select()} />
              <Bouton icone={<Copy size={15} />} onClick={() => { copier(lien); toast("Lien copié."); }}>Copier</Bouton>
            </div>
            <span className="small muted">Ce lien ne s'affiche qu'une fois et sert pour une seule personne. Il est valable 14 jours.</span>
            {local && <Alerte type="info">Pour l'instant l'appli tourne seulement sur cet ordinateur. Le lien marchera pour les autres quand elle sera en ligne.</Alerte>}
          </div>
        )}
        <div className="row"><Bouton icone={<Link2 size={15} />} chargement={charge} onClick={creer}>Créer un lien pour la personne qui fait le planning</Bouton></div>
      </div>
    </Carte>
  );
}
