import { useState } from "react";
import { api } from "../../api";
import { Alerte, Bouton, Champ, Modale } from "../../components/ui";

export type Periode = { personne: number; nom: string; statut: string; du: string; au: string; jours: number; texte: string };
type DejaPlanifie = { date: string; annee: number; mois: number; jour: number; nom_mois: string; symbole: string };
type Reponse = { nom: string; texte: string; retirer: boolean; jours: number; deja_planifies: DejaPlanifie[]; periodes: Periode[] };

/** Poser des vacances d'une date à une autre, même sur plusieurs mois, même pour des mois pas encore faits. */
export function ModaleVacances({ maisonId, personnes, du0, onFermer, onFait }: {
  maisonId: number; personnes: { id: number; nom: string }[]; du0?: string; onFermer: () => void; onFait: () => void;
}) {
  const [personne, setPersonne] = useState<number | "">("");
  const [du, setDu] = useState(du0 ?? "");
  const [au, setAu] = useState("");
  const [charge, setCharge] = useState(false);
  const [erreur, setErreur] = useState("");
  const [fait, setFait] = useState<Reponse | null>(null);

  async function poser() {
    setErreur("");
    if (!personne) { setErreur("Choisissez la personne."); return; }
    if (!du) { setErreur("Choisissez le premier jour de vacances."); return; }
    setCharge(true);
    try {
      const r = await api.post<Reponse>(`/maisons/${maisonId}/vacances`, { personne, du, au: au || du });
      setFait(r);
      onFait();
    } catch (x) { setErreur((x as Error).message); }
    setCharge(false);
  }

  if (fait) {
    const mois = [...new Set(fait.deja_planifies.map((d) => `${d.nom_mois} ${d.annee}`))];
    return (
      <Modale titre="Vacances" onFermer={onFermer} pied={<Bouton variante="primary" onClick={onFermer}>Terminé</Bouton>}>
        <div className="col gap-12">
          {fait.jours > 0
            ? <Alerte type="ok">C'est noté : {fait.nom} est en vacances {fait.texte}. L'appli ne lui donnera aucune case ces jours-là.</Alerte>
            : <Alerte type="warn">Rien n'a été changé.</Alerte>}
          {fait.deja_planifies.length > 0 && (
            <Alerte type="warn">
              {fait.nom} a déjà {fait.deja_planifies.length} case{fait.deja_planifies.length > 1 ? "s" : ""} dans le planning de {mois.join(" et ")} :{" "}
              {fait.deja_planifies.map((d) => `${d.jour} ${d.nom_mois} (${d.symbole})`).join(", ")}.
              Ces jours-là ne sont pas encore en vacances. Ouvrez ce planning et cliquez « Quelqu'un est absent » : l'appli propose qui la remplace.
            </Alerte>
          )}
        </div>
      </Modale>
    );
  }

  return (
    <Modale titre="Poser des vacances" sous="Du premier au dernier jour. Ça marche sur plusieurs mois, et aussi pour les mois qui ne sont pas encore faits." onFermer={onFermer}
      pied={<><Bouton onClick={onFermer}>Annuler</Bouton><Bouton variante="primary" chargement={charge} onClick={poser}>Poser les vacances</Bouton></>}>
      <div className="col gap-16">
        <Champ label="Qui part en vacances ?">
          <select className="input" value={personne} onChange={(x) => setPersonne(x.target.value ? Number(x.target.value) : "")}>
            <option value="">Choisir…</option>
            {personnes.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
          </select>
        </Champ>
        <div className="grid-2">
          <Champ label="Premier jour"><input className="input" type="date" value={du} onChange={(x) => { setDu(x.target.value); if (au && x.target.value > au) setAu(""); }} /></Champ>
          <Champ label="Dernier jour" aide="Vide : un seul jour."><input className="input" type="date" value={au} min={du || undefined} onChange={(x) => setAu(x.target.value)} /></Champ>
        </div>
        {erreur && <Alerte type="danger">{erreur}</Alerte>}
      </div>
    </Modale>
  );
}

/** La liste des vacances déjà posées, avec « Retirer ». */
export function ListeVacances({ maisonId, periodes, onChange }: { maisonId: number; periodes: Periode[]; onChange: () => void }) {
  const [enCours, setEnCours] = useState("");
  async function retirer(p: Periode) {
    setEnCours(`${p.personne}-${p.du}`);
    try { await api.post(`/maisons/${maisonId}/vacances`, { personne: p.personne, du: p.du, au: p.au, retirer: true }); onChange(); } catch { /* la liste se recharge */ }
    setEnCours("");
  }
  if (!periodes.length) return <div className="card-body muted">Aucune vacance posée pour cette année. Cliquez « Poser des vacances ».</div>;
  return (
    <table className="table">
      <tbody>
        {periodes.map((p) => (
          <tr key={`${p.personne}-${p.du}`}>
            <td><span className="strong">{p.nom}</span> <span className="muted small">{p.statut === "remplacant" ? "remplaçant" : "fixe"}</span></td>
            <td>{p.texte}</td>
            <td className="num muted">{p.jours} jour{p.jours > 1 ? "s" : ""}</td>
            <td className="r"><Bouton chargement={enCours === `${p.personne}-${p.du}`} onClick={() => retirer(p)}>Retirer</Bouton></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
