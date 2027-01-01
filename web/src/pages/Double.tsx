import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import QRCode from "qrcode";
import { ShieldCheck } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Champ } from "../components/ui";
import { Logo } from "../components/Logo";
import { useApp } from "../contexte";

/** Régler la double connexion : le code à 6 chiffres d'une appli d'authentification (la même que pour tipee). */
export default function Double() {
  const { moi, recharger } = useApp();
  const nav = useNavigate();
  const [secret, setSecret] = useState("");
  const [image, setImage] = useState("");
  const [code, setCode] = useState("");
  const [mdp, setMdp] = useState("");
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(false);
  const active = !!moi?.double;

  useEffect(() => {
    if (active || secret) return;
    api.post<{ secret: string; lien: string }>("/moi/double/preparer")
      .then(async (r) => { setSecret(r.secret); setImage(await QRCode.toDataURL(r.lien, { margin: 1, width: 220 })); })
      .catch((x) => setErreur((x as Error).message));
  }, [active, secret]);

  async function activer(e: React.FormEvent) {
    e.preventDefault();
    setErreur(""); setCharge(true);
    try { await api.post("/moi/double/activer", { code }); await recharger(); setCode(""); }
    catch (x) { setErreur((x as Error).message); }
    setCharge(false);
  }
  async function retirer(e: React.FormEvent) {
    e.preventDefault();
    setErreur(""); setCharge(true);
    try { await api.post("/moi/double/retirer", { mot_de_passe: mdp }); setSecret(""); setMdp(""); await recharger(); }
    catch (x) { setErreur((x as Error).message); }
    setCharge(false);
  }

  return (
    <div className="page" style={{ maxWidth: 560, margin: "40px auto", padding: "0 20px" }}>
      <div className="row gap-8" style={{ marginBottom: 18 }}><Logo taille={30} /><span className="strong" style={{ fontSize: 18 }}>BDM</span></div>
      <div className="card" style={{ padding: 24 }}>
        <h1 style={{ fontSize: 22 }}><ShieldCheck size={20} style={{ verticalAlign: -3, marginRight: 6 }} />Double connexion</h1>
        {active ? (
          <>
            <p className="mt-8">C'est activé. À chaque connexion, BDM demande votre mot de passe, puis le code à 6 chiffres de votre appli.</p>
            {erreur && <div className="mt-12"><Alerte type="danger">{erreur}</Alerte></div>}
            <div className="row gap-8 mt-16"><Bouton variante="primary" onClick={() => nav("/")}>Continuer</Bouton></div>
            {!moi?.double_obligatoire && (
              <form onSubmit={retirer} className="mt-16" style={{ borderTop: "1px solid var(--line)", paddingTop: 16 }}>
                <Champ label="Pour l'enlever, écrivez votre mot de passe">
                  <input className="input" type="password" value={mdp} onChange={(e) => setMdp(e.target.value)} autoComplete="current-password" />
                </Champ>
                <div className="mt-8"><Bouton type="submit" chargement={charge}>Enlever la double connexion</Bouton></div>
              </form>
            )}
          </>
        ) : (
          <form onSubmit={activer}>
            <p className="mt-8">Pour protéger les données de l'équipe, BDM demande un code en plus du mot de passe. C'est la même appli que pour tipee.</p>
            <ol className="mt-12" style={{ paddingLeft: 20, lineHeight: 1.7 }}>
              <li>Ouvrez votre appli d'authentification sur votre téléphone (Google Authenticator ou une autre).</li>
              <li>Appuyez sur « + », puis scannez ce code.</li>
              <li>Écrivez ci-dessous le code à 6 chiffres qu'elle affiche.</li>
            </ol>
            <div className="mt-12" style={{ textAlign: "center" }}>
              {image ? <img src={image} width={220} height={220} alt="Code à scanner avec l'appli d'authentification" /> : <div className="muted">Préparation…</div>}
              {secret && <div className="tiny muted mt-4">Impossible de scanner ? Entrez cette clé à la main : <span className="num" style={{ userSelect: "all" }}>{secret.replace(/(.{4})/g, "$1 ").trim()}</span></div>}
            </div>
            {erreur && <div className="mt-12"><Alerte type="danger">{erreur}</Alerte></div>}
            <div className="mt-12">
              <Champ label="Code à 6 chiffres">
                <input className="input num" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} autoFocus />
              </Champ>
            </div>
            <div className="row gap-8 mt-16">
              <Bouton variante="primary" type="submit" chargement={charge}>Activer</Bouton>
              {!moi?.double_obligatoire && <Bouton onClick={() => nav("/")}>Plus tard</Bouton>}
              {moi?.double_obligatoire && <Bouton onClick={async () => { await api.post("/deconnexion"); await recharger(); nav("/connexion"); }}>Se déconnecter</Bouton>}
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
