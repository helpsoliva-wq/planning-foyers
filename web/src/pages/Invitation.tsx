import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CalendarCheck2 } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Chargement } from "../components/ui";
import { useApp } from "../contexte";

export const CLE_INVITATION = "pf_invitation";

/** La page du lien reçu : « vous êtes invité·e à faire le planning de telle maison ». */
export default function Invitation() {
  const { jeton } = useParams();
  const { moi, recharger } = useApp();
  const nav = useNavigate();
  const [maison, setMaison] = useState<string | null>(null);
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(false);

  async function accepter() {
    setCharge(true);
    try {
      const r = await api.post<{ maison: number }>(`/invitations/${jeton}/accepter`);
      sessionStorage.removeItem(CLE_INVITATION);
      await recharger();
      nav(`/m/${r.maison}`);
    } catch (x) { setErreur((x as Error).message); setCharge(false); }
  }

  useEffect(() => {
    api.get<{ maison: string }>(`/invitations/${jeton}`).then((r) => {
      setMaison(r.maison);
      // Revenue ici juste après avoir créé son compte ou s'être connectée : on entre directement.
      if (moi && sessionStorage.getItem(CLE_INVITATION) === jeton) accepter();
    }).catch((x) => { sessionStorage.removeItem(CLE_INVITATION); setErreur((x as Error).message); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jeton, moi?.email]);

  const suite = (vers: string) => { sessionStorage.setItem(CLE_INVITATION, jeton ?? ""); nav(vers); };

  return (
    <div style={{ maxWidth: 520, margin: "0 auto", padding: "72px 24px" }}>
      <div className="row" style={{ marginBottom: 24 }}>
        <div className="logo-mark" style={{ background: "var(--brand)", color: "#fff" }}><CalendarCheck2 size={18} /></div>
        <h1>Planning des foyers</h1>
      </div>
      <div className="card card-body col gap-16">
        {erreur ? (
          <>
            <Alerte type="warn">{erreur}</Alerte>
            <Link to="/">Aller à l'accueil</Link>
          </>
        ) : maison === null ? <Chargement /> : (
          <>
            <div>
              <h2>Vous êtes invité·e à faire le planning de « {maison} »</h2>
              <p className="muted mt-8">La maison est déjà réglée : l'équipe, les postes et les règles sont remplis. Vous pouvez faire le planning et le modifier.</p>
            </div>
            {moi ? (
              <Bouton variante="primary" taille="lg" chargement={charge} onClick={accepter}>Ouvrir le planning</Bouton>
            ) : (
              <div className="col gap-8">
                <Bouton variante="primary" taille="lg" onClick={() => suite("/inscription")}>Choisir mon mot de passe</Bouton>
                <Bouton variante="ghost" onClick={() => suite("/connexion")}>J'ai déjà un compte</Bouton>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
