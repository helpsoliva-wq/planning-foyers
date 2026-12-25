import { useEffect, useState } from "react";
import { Copy, Link2 } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Carte, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import { copier } from "../util";
import { Link } from "react-router-dom";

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
  const [journal, setJournal] = useState<{ quand: string; email: string; evenement: string }[] | null>(null);
  const MOTS: Record<string, string> = { connexion: "s'est connecté·e", refus: "mauvais mot de passe", bloque: "essai refusé : adresse bloquée 15 minutes", deconnexion: "s'est déconnecté·e", compte: "a créé son compte", inactif: "déconnecté·e après un long moment sans activité" };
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
        <div className="row-wrap">
          <Bouton onClick={async () => { try { setJournal(journal ? null : await api.get(`${base}/journal_acces`)); } catch (x) { toast((x as Error).message, true); } }}>{journal ? "Cacher le journal des connexions" : "Voir qui s'est connecté"}</Bouton>
          <Link to="/securite" className="small">La sécurité de BDM</Link>
        </div>
        {journal && (journal.length === 0 ? <span className="muted small">Rien pour l'instant.</span> : (
          <div className="col gap-4 small">
            {journal.map((x, i) => (
              <div key={i} className="row" style={{ gap: 10 }}>
                <span className="muted" style={{ width: 150 }}>{new Date(x.quand).toLocaleString("fr-CH", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>
                <span className="strong">{x.email}</span>
                <span className={x.evenement === "refus" || x.evenement === "bloque" ? "" : "muted"} style={x.evenement === "refus" || x.evenement === "bloque" ? { color: "var(--danger, #dc2626)" } : undefined}>{MOTS[x.evenement] ?? x.evenement}</span>
              </div>
            ))}
          </div>
        ))}
      </div>
    </Carte>
  );
}
