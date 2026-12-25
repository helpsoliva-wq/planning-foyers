import { Link } from "react-router-dom";
import { Check, Clock } from "lucide-react";
import { Logo } from "../components/Logo";

const GARDE = ["Prénom et nom des membres de l'équipe", "Fixe ou remplaçant, taux, postes", "Le planning, les vacances, les heures", "L'e-mail de la personne qui se connecte"];
const JAMAIS = ["Aucune donnée de santé", "Aucun motif d'absence : on écrit « absent », c'est tout", "Aucun nom de résident", "Aucun motif de rendez-vous"];
const FAIT = [
  ["Les noms ne partent jamais au calcul", "Le moteur qui fait le planning ne reçoit que des numéros. Un garde automatique bloque tout envoi qui contiendrait un nom."],
  ["Les mots de passe sont illisibles", "Ils sont transformés avant d'être rangés. Même nous, nous ne pouvons pas les relire."],
  ["Blocage après 5 mauvais mots de passe", "L'adresse est bloquée 15 minutes. Deviner un mot de passe devient très long."],
  ["Déconnexion automatique", "Après un long moment sans rien faire, il faut se reconnecter."],
  ["Chacun ses droits", "Une seule personne règle la maison. Les autres font le planning, sans toucher aux réglages ni aux accès."],
  ["Chaque maison est fermée aux autres", "Un compte ne voit que ses maisons. C'est vérifié par un essai automatique sur chaque page."],
  ["Un journal des accès", "Qui s'est connecté, quand, et les essais refusés."],
  ["Un historique du planning", "Chaque modification est notée : qui, quoi, quand. On peut revenir en arrière."],
  ["Des essais de sécurité automatiques", "À chaque changement du logiciel, chaque page est essayée sans compte, puis avec le compte d'une autre maison. Tout doit être refusé."],
];
const A_VENIR = [
  "Hébergement en Suisse, avec un contrat écrit sur les données",
  "Connexion chiffrée partout et base de données chiffrée",
  "Sauvegarde chaque nuit, avec un essai de restauration",
  "Code envoyé par e-mail à chaque connexion",
  "Test par une société suisse indépendante avant l'ouverture à d'autres maisons",
];

/** Une page simple, à montrer à n'importe qui : ce que BDM garde, et comment c'est protégé. */
export default function Securite() {
  return (
    <div style={{ maxWidth: 860, margin: "0 auto", padding: "40px 24px 64px" }} className="col gap-24">
      <div className="row" style={{ gap: 12 }}><Logo taille={36} /><h1 className="grow">La sécurité de BDM</h1><Link to="/">Retour</Link></div>
      <p className="muted" style={{ fontSize: 16 }}>BDM garde le moins de données possible, et chaque protection peut être prouvée.</p>
      <div className="grid-2">
        <div className="card card-body col gap-8"><h3>Ce que BDM garde</h3>{GARDE.map((x) => <div key={x}>{x}</div>)}</div>
        <div className="card card-body col gap-8"><h3>Ce que BDM ne garde jamais</h3>{JAMAIS.map((x) => <div key={x}>{x}</div>)}</div>
      </div>
      <div className="card card-body col gap-12">
        <h3>Ce qui protège vos données aujourd'hui</h3>
        {FAIT.map(([t, d]) => (
          <div key={t} className="row" style={{ alignItems: "flex-start", gap: 10 }}>
            <Check size={18} style={{ color: "var(--primary)", flex: "none", marginTop: 2 }} />
            <div><div className="strong">{t}</div><div className="muted small">{d}</div></div>
          </div>
        ))}
      </div>
      <div className="card card-body col gap-12">
        <h3>Ce qui sera ajouté avant la mise en ligne</h3>
        {A_VENIR.map((t) => (
          <div key={t} className="row" style={{ gap: 10 }}><Clock size={17} className="muted" style={{ flex: "none" }} /><span>{t}</span></div>
        ))}
      </div>
      <p className="muted small">Aucun logiciel en ligne n'est impossible à attaquer. Notre engagement : rendre l'attaque difficile, garder très peu de données, le voir si cela arrive, prévenir et restaurer.</p>
    </div>
  );
}
