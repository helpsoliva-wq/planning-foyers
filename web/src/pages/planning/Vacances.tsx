import { useState } from "react";
import { api } from "../../api";
import { Alerte, Bouton, Champ, Modale } from "../../components/ui";

export type Periode = { personne: number; poste?: number; nom: string; statut: string; du: string; au: string; jours: number; texte: string };
type DejaPlanifie = { date: string; annee: number; mois: number; jour: number; nom_mois: string; symbole: string };
type Reponse = { nom: string; texte: string; retirer: boolean; jours: number; deja_planifies: DejaPlanifie[]; periodes: Periode[]; resident?: boolean; cases_enlevees?: { mois: string; cases: number }[]; mois_valides?: string[] };

/** Poser des vacances d'une date à une autre, même sur plusieurs mois, même pour des mois pas encore faits. */
export function ModaleVacances({ maisonId, personnes, accompagnements = [], du0, onFermer, onFait }: {
  maisonId: number; personnes: { id: number; nom: string }[]; accompagnements?: { id: number; symbole: string }[]; du0?: string; onFermer: () => void; onFait: () => void;
}) {
  const [personne, setPersonne] = useState<number | "">("");
  const [pour, setPour] = useState<"equipe" | "resident">("equipe");
  const [poste, setPoste] = useState<number | "">("");
  const [du, setDu] = useState(du0 ?? "");
  const [au, setAu] = useState("");
  const [charge, setCharge] = useState(false);
  const [erreur, setErreur] = useState("");
  const [fait, setFait] = useState<Reponse | null>(null);

  async function poser() {
    setErreur("");
    if (pour === "equipe" && !personne) { setErreur("Choisissez la personne."); return; }
    if (pour === "resident" && !poste) { setErreur("Choisissez l'accompagnement du résident."); return; }
    if (!du) { setErreur("Choisissez le premier jour."); return; }
    setCharge(true);
    try {
      const r = await api.post<Reponse>(`/maisons/${maisonId}/vacances`, pour === "resident" ? { poste, du, au: au || du } : { personne, du, au: au || du });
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
          {fait.jours > 0 && fait.resident
            ? <Alerte type="ok">C'est noté : {fait.nom.toLowerCase()} n'est pas là {fait.texte}. Son accompagnement n'est pas à couvrir ces jours-là.</Alerte>
            : fait.jours > 0
            ? <Alerte type="ok">C'est noté : {fait.nom} est en vacances {fait.texte}. L'appli ne lui donnera aucune case ces jours-là.</Alerte>
            : <Alerte type="warn">Rien n'a été changé.</Alerte>}
          {(fait.cases_enlevees ?? []).map((c) => (
            <Alerte key={c.mois} type="info">Dans le planning de {c.mois}, {c.cases} case{c.cases > 1 ? "s ont été enlevées" : " a été enlevée"} : ces personnes sont libres ces jours-là.</Alerte>
          ))}
          {(fait.mois_valides ?? []).length > 0 && <Alerte type="warn">{fait.mois_valides!.join(" et ")} : planning déjà validé, il n'a pas été touché.</Alerte>}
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
        {accompagnements.length > 0 && (
          <Champ label="C'est pour qui ?">
            <div className="seg" style={{ alignSelf: "flex-start" }}>
              <button type="button" className={pour === "equipe" ? "on" : ""} onClick={() => setPour("equipe")}>Quelqu'un de l'équipe</button>
              <button type="button" className={pour === "resident" ? "on" : ""} onClick={() => setPour("resident")}>Un résident</button>
            </div>
          </Champ>
        )}
        {pour === "equipe" ? (
          <Champ label="Qui part en vacances ?">
            <select className="input" value={personne} onChange={(x) => setPersonne(x.target.value ? Number(x.target.value) : "")}>
              <option value="">Choisir…</option>
              {personnes.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
            </select>
          </Champ>
        ) : (
          <Champ label="Le résident de quel accompagnement ?" aide="Vacances ou week-end : on n'écrit pas pourquoi. Ces jours-là, BDM ne met personne sur ce poste.">
            <select className="input" value={poste} onChange={(x) => setPoste(x.target.value ? Number(x.target.value) : "")}>
              <option value="">Choisir…</option>
              {accompagnements.map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
            </select>
          </Champ>
        )}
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
    setEnCours(`${p.personne}-${p.poste ?? 0}-${p.du}`);
    try { await api.post(`/maisons/${maisonId}/vacances`, { ...(p.poste ? { poste: p.poste } : { personne: p.personne }), du: p.du, au: p.au, retirer: true }); onChange(); } catch { /* la liste se recharge */ }
    setEnCours("");
  }
  if (!periodes.length) return <div className="card-body muted">Aucune vacance posée pour cette année. Cliquez « Poser des vacances ».</div>;
  return (
    <table className="table">
      <tbody>
        {periodes.map((p) => (
          <tr key={`${p.personne}-${p.poste ?? 0}-${p.du}`}>
            <td><span className="strong">{p.nom}</span> <span className="muted small">{p.statut === "resident" ? "pas à couvrir" : p.statut === "remplacant" ? "remplaçant" : "fixe"}</span></td>
            <td>{p.texte}</td>
            <td className="num muted">{p.jours} jour{p.jours > 1 ? "s" : ""}</td>
            <td className="r"><Bouton chargement={enCours === `${p.personne}-${p.poste ?? 0}-${p.du}`} onClick={() => retirer(p)}>Retirer</Bouton></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
