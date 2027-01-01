import { useState } from "react";
import { ClipboardPaste, ShieldCheck } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Carte, Champ } from "../components/ui";
import { useMaison } from "../contexte";
import type { Maison } from "../types";
import { MOIS } from "../util";

type GenreLigne = "personne" | "interim" | "ignore";
type GenreSymbole = "poste" | "vacances" | "absence" | "ignore";
type Apercu = {
  lignes: { nom: string; taux: number | null; genre: GenreLigne; cases: number; connue: boolean }[];
  symboles: { symbole: string; fois: number; genre: GenreSymbole; connu: boolean }[];
  avertissements: string[];
};
type Resultat = { maison: Maison; personnes: number; cases: number };

/** « J'ai déjà mon planning » : on colle la grille, l'appli montre ce qu'elle a compris, puis on confirme. */
export default function Coller({ moisFixe, onFait, onRetour }: { moisFixe?: string; onFait: (r: Resultat) => void; onRetour?: () => void }) {
  const { maison } = useMaison();
  const [mois, setMois] = useState(moisFixe ?? maison.premier_mois);
  const [texte, setTexte] = useState("");
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [erreur, setErreur] = useState("");
  const [charge, setCharge] = useState(false);
  const [an, mo] = (mois || "").split("-").map(Number);

  async function envoyer(essai: boolean) {
    setErreur("");
    if (!an || !mo) { setErreur("Choisissez le mois de ce planning."); return; }
    setCharge(true);
    try {
      const corps = {
        annee: an, mois: mo, texte, essai,
        symboles: apercu ? Object.fromEntries(apercu.symboles.map((s) => [s.symbole, s.genre])) : {},
        lignes: apercu ? Object.fromEntries(apercu.lignes.map((l, i) => [i, l.genre])) : {},
      };
      if (essai) setApercu(await api.post<Apercu>(`/maisons/${maison.id}/coller`, corps));
      else onFait(await api.post<Resultat>(`/maisons/${maison.id}/coller`, corps));
    } catch (x) { setErreur((x as Error).message); }
    setCharge(false);
  }

  if (!apercu) {
    return (
      <Carte titre="Collez votre planning">
        <div className="col gap-16">
          <div className="muted">
            Ouvrez votre planning (Excel ou un tableau), sélectionnez la grille, copiez, puis collez-la ici.
            Il faut une ligne par personne : son nom, puis une case par jour.
          </div>
          <pre className="exemple-grille">{"Nom          1    2    3    4    5   …\nAna Berger   AB   AB        V    V\nBruno Costa       G    G    vac  vac"}</pre>
          {!moisFixe && (
            <Champ label="C'est le planning de quel mois ?">
              <input className="input" type="month" style={{ maxWidth: 200 }} value={mois} onChange={(e) => setMois(e.target.value)} />
            </Champ>
          )}
          <textarea className="input coller-zone" rows={10} autoFocus value={texte} onChange={(e) => setTexte(e.target.value)}
            placeholder="Cliquez ici, puis collez (Cmd + V)" spellCheck={false} />
          <div className="row small muted"><ShieldCheck size={15} />Collez seulement la grille des symboles. Jamais de rendez-vous ni de notes : un texte long est ignoré.</div>
          {erreur && <Alerte type="warn">{erreur}</Alerte>}
          <div className="row">
            <div className="grow" />
            {onRetour && <Bouton onClick={onRetour}>Retour</Bouton>}
            <Bouton variante="primary" icone={<ClipboardPaste size={15} />} chargement={charge} disabled={!texte.trim()} onClick={() => envoyer(true)}>Lire mon planning</Bouton>
          </div>
        </div>
      </Carte>
    );
  }

  const gens = apercu.lignes.filter((l) => l.genre === "personne").length;
  const postes = apercu.symboles.filter((s) => s.genre === "poste").length;
  const majLigne = (i: number, genre: GenreLigne) => setApercu({ ...apercu, lignes: apercu.lignes.map((l, k) => (k === i ? { ...l, genre } : l)) });
  const majSymbole = (i: number, genre: GenreSymbole) => setApercu({ ...apercu, symboles: apercu.symboles.map((s, k) => (k === i ? { ...s, genre } : s)) });
  return (
    <div className="col gap-16">
      <Alerte type="info">
        Voici ce que j'ai compris pour {MOIS[mo - 1]} {an} : <b>{gens} personnes</b> et <b>{postes} postes</b>. Corrigez si besoin, puis continuez.
      </Alerte>
      {apercu.avertissements.map((a) => <Alerte key={a} type="warn">{a}</Alerte>)}
      <div className="grid-2" style={{ alignItems: "start" }}>
        <Carte titre="Les lignes" pad={false}>
          <table className="table">
            <thead><tr><th>Nom lu</th><th className="r">Cases</th><th>C'est…</th></tr></thead>
            <tbody>
              {apercu.lignes.map((l, i) => (
                <tr key={i}>
                  <td><span className="strong">{l.nom}</span>{l.taux ? <span className="muted small"> {l.taux} %</span> : null}{l.connue && <span className="badge badge-neutre" style={{ marginLeft: 8 }}>déjà dans l'équipe</span>}</td>
                  <td className="r num">{l.cases}</td>
                  <td>
                    <select className="input input-sm" value={l.genre} onChange={(e) => majLigne(i, e.target.value as GenreLigne)}>
                      <option value="personne">une personne</option>
                      <option value="interim">l'intérim (à remplacer)</option>
                      <option value="ignore">à ne pas prendre</option>
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Carte>
        <Carte titre="Les symboles" pad={false}>
          <table className="table">
            <thead><tr><th>Symbole</th><th className="r">Vu</th><th>C'est…</th></tr></thead>
            <tbody>
              {apercu.symboles.map((s, i) => (
                <tr key={s.symbole}>
                  <td><span className="strong">{s.symbole}</span>{s.connu && <span className="badge badge-neutre" style={{ marginLeft: 8 }}>poste connu</span>}</td>
                  <td className="r num">{s.fois} fois</td>
                  <td>
                    <select className="input input-sm" value={s.genre} onChange={(e) => majSymbole(i, e.target.value as GenreSymbole)}>
                      <option value="poste">un poste</option>
                      <option value="vacances">des vacances</option>
                      <option value="absence">une absence</option>
                      <option value="ignore">à ne pas prendre</option>
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Carte>
      </div>
      {erreur && <Alerte type="warn">{erreur}</Alerte>}
      <div className="row">
        <span className="muted small grow">Une absence est gardée sans motif. Les horaires des postes se vérifient juste après.</span>
        <Bouton onClick={() => setApercu(null)}>Recoller</Bouton>
        <Bouton variante="primary" chargement={charge} disabled={!gens || !postes} onClick={() => envoyer(false)}>C'est bon, continuer</Bouton>
      </div>
    </div>
  );
}
