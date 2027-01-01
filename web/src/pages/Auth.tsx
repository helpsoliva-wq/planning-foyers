import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck, Sparkles, Timer } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Champ } from "../components/ui";
import { Logo } from "../components/Logo";
import { useApp } from "../contexte";

export default function Auth({ mode }: { mode: "connexion" | "inscription" }) {
  const { recharger } = useApp();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [nom, setNom] = useState("");
  const [mdp, setMdp] = useState("");
  const [code, setCode] = useState("");
  const [etape, setEtape] = useState<"form" | "code">("form");
  const [par, setPar] = useState<"email" | "appli">("email");
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(false);

  async function envoyer(e: React.FormEvent) {
    e.preventDefault();
    setErreur("");
    setCharge(true);
    try {
      if (etape === "code") {
        await api.post("/connexion/code", { code });
      } else {
        const r = await api.post<{ code_requis: boolean; par?: "email" | "appli" }>(mode === "connexion" ? "/connexion" : "/compte",
          { email, nom, mot_de_passe: mdp, invitation: sessionStorage.getItem("pf_invitation") });
        if (r.code_requis) { setPar(r.par ?? "email"); setEtape("code"); setCharge(false); return; }
      }
      await recharger();
      const invitation = sessionStorage.getItem("pf_invitation");
      nav(invitation ? `/invitation/${invitation}` : "/");
    } catch (x) {
      setErreur((x as Error).message);
    }
    setCharge(false);
  }

  return (
    <div className="auth">
      <div className="auth-gauche">
        <div className="logo" style={{ padding: 0 }}><Logo taille={36} />BDM</div>
        <div>
          <h1>Le planning du mois en 10 minutes. Les modifications en quelques clics.</h1>
          <div className="points">
            <div><ShieldCheck size={18} /><span>Zéro faute CCT, prouvé par un contrôle indépendant à chaque changement.</span></div>
            <div><Timer size={18} /><span>Un absent ce matin : 3 solutions classées en quelques secondes, la liste à recopier dans tipee.</span></div>
            <div><Sparkles size={18} /><span>Chaque case explique son choix. Les heures sont justes à la minute près.</span></div>
          </div>
        </div>
        <div className="small" style={{ color: "#5eead4" }}>Les noms restent dans l'appli. Le calcul ne reçoit que des numéros. <Link to="/securite" style={{ color: "#fff", textDecoration: "underline" }}>La sécurité de BDM</Link></div>
      </div>
      <div className="auth-droite">
        <form className="auth-form" onSubmit={envoyer}>
          <div>
            <h1>{etape === "code" ? "Code de confirmation" : mode === "connexion" ? "Connexion" : "Créer un compte"}</h1>
            <p className="muted mt-4">{etape === "code" ? (par === "appli" ? "Ouvrez votre appli d'authentification et écrivez le code à 6 chiffres de BDM." : `Un code à 6 chiffres vient d'être envoyé à ${email}.`) : "Pour la personne qui fait le planning de l'équipe."}</p>
          </div>
          {erreur && <Alerte type="danger">{erreur}</Alerte>}
          {etape === "code" ? (
            <Champ label={par === "appli" ? "Code de l'appli" : "Code reçu par e-mail"}>
              <input className="input num" inputMode="numeric" autoFocus value={code} onChange={(e) => setCode(e.target.value)} maxLength={6} />
            </Champ>
          ) : (
            <>
              {mode === "inscription" && (
                <Champ label="Votre nom"><input className="input" value={nom} onChange={(e) => setNom(e.target.value)} autoComplete="name" /></Champ>
              )}
              <Champ label="Adresse e-mail"><input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" autoFocus /></Champ>
              <Champ label="Mot de passe" aide={mode === "inscription" ? "Au moins 10 caractères." : undefined}>
                <input className="input" type="password" required value={mdp} onChange={(e) => setMdp(e.target.value)} autoComplete={mode === "connexion" ? "current-password" : "new-password"} />
              </Champ>
            </>
          )}
          <Bouton variante="primary" taille="lg" type="submit" chargement={charge}>
            {etape === "code" ? "Confirmer" : mode === "connexion" ? "Se connecter" : "Créer le compte"}
          </Bouton>
          {etape === "form" && (
            <p className="small muted" style={{ textAlign: "center" }}>
              {mode === "connexion" ? <>Pas encore de compte ? <Link to="/inscription">Créer un compte</Link></> : <>Déjà un compte ? <Link to="/connexion">Se connecter</Link></>}
            </p>
          )}
        </form>
      </div>
    </div>
  );
}
