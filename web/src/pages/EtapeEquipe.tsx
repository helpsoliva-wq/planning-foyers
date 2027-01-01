import { useState } from "react";
import { ClipboardPaste, Plus, SlidersHorizontal, Star, Trash2 } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Carte, Champ, Modale, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import type { Maison, Personne, Preferences } from "../types";
import { JOURS_COURTS, classes, enHeures, heuresVersMinutes } from "../util";

function nouvelle(prenom = "", nom = ""): Personne {
  return { prenom, nom, statut: "fixe", taux: 100, volume_mois: 155 * 60, postes: [], referent: [], solde: 0, heures_annee: 0, heures_annee_au: "", fin_contrat: null, jours_impossibles: [], preferences: {}, remarques: "" };
}

export default function EtapeEquipe({ onSuivant, onRetour }: { onSuivant?: () => void; onRetour?: () => void }) {
  const { maison, setMaison } = useMaison();
  const toast = useToast();
  const [gens, setGens] = useState<Personne[]>(maison.personnes.map((p) => ({ ...p })));
  const [coller, setColler] = useState(false);
  const [texte, setTexte] = useState("");
  const [detail, setDetail] = useState<number | null>(null);
  const [charge, setCharge] = useState(false);
  const [erreur, setErreur] = useState("");
  const postes = maison.postes;

  const maj = (i: number, ch: Partial<Personne>) => setGens((l) => l.map((p, k) => (k === i ? { ...p, ...ch } : p)));
  const basculer = (liste: number[], v: number) => (liste.includes(v) ? liste.filter((x) => x !== v) : [...liste, v]);

  function ajouterListe() {
    const lignes = texte.split(/\n/).map((l) => l.trim()).filter(Boolean);
    const nouvelles = lignes.map((l) => {
      const parts = l.replace(/[,;\t]+/g, " ").split(/\s+/);
      const prenom = parts.shift() ?? "";
      return { ...nouvelle(prenom, parts.join(" ")), postes: postes.map((p) => p.id) };
    });
    setGens((g) => [...g.filter((p) => p.prenom || p.nom), ...nouvelles]);
    setTexte("");
    setColler(false);
  }

  async function enregistrer() {
    setErreur("");
    if (gens.some((p) => (p.prenom || p.nom) && p.postes.length === 0)) {
      setErreur("Chaque personne doit savoir faire au moins un poste : cochez ses postes.");
      return;
    }
    setCharge(true);
    try {
      const m = await api.put<Maison>(`/maisons/${maison.id}/personnes`, gens);
      setMaison(m);
      setGens(m.personnes.map((p) => ({ ...p })));
      if (onSuivant) onSuivant(); else toast("Équipe enregistrée.");
    } catch (x) {
      setErreur((x as Error).message);
    }
    setCharge(false);
  }

  const fixes = gens.filter((p) => p.statut === "fixe").length;
  return (
    <>
      <Carte titre={`L'équipe (${gens.length} personnes : ${fixes} fixes, ${gens.length - fixes} remplaçants)`}
        actions={<Bouton taille="sm" icone={<ClipboardPaste size={15} />} onClick={() => setColler(true)}>Coller une liste de noms</Bouton>} pad={false}>
        <div style={{ overflowX: "auto" }}>
          <table className="table table-saisie">
            <thead>
              <tr>
                <th>Prénom</th><th>Nom</th><th>Statut</th><th>Taux / volume voulu</th><th>Postes qu'elle fait</th>
                <th title="Personne de référence d'un accompagnement">Référent·e</th><th>Solde tipee</th><th>Heures depuis le 1er janv.</th><th>Fin de contrat</th><th />
              </tr>
            </thead>
            <tbody>
              {gens.length === 0 && (
                <tr><td colSpan={10}><div className="vide">Collez la liste des noms (un par ligne), ou ajoutez une personne.</div></td></tr>
              )}
              {gens.map((p, i) => (
                <tr key={p.id ?? `n${i}`}>
                  <td><input className="input input-sm" style={{ width: 110 }} value={p.prenom} onChange={(e) => maj(i, { prenom: e.target.value })} /></td>
                  <td><input className="input input-sm" style={{ width: 120 }} value={p.nom} onChange={(e) => maj(i, { nom: e.target.value })} /></td>
                  <td>
                    <select className="input input-sm" value={p.statut} onChange={(e) => maj(i, { statut: e.target.value as Personne["statut"] })}>
                      <option value="fixe">Fixe</option><option value="remplacant">Remplaçant</option>
                    </select>
                  </td>
                  <td>
                    {p.statut === "fixe" ? (
                      <div className="row gap-4"><input className="input input-sm num" style={{ width: 56 }} inputMode="numeric" value={p.taux} onChange={(e) => maj(i, { taux: Math.min(100, Number(e.target.value.replace(/\D/g, "")) || 0) })} /><span className="muted">%</span></div>
                    ) : (
                      <div className="row gap-4"><input className="input input-sm num" style={{ width: 64 }} value={enHeures(p.volume_mois)} onChange={(e) => maj(i, { volume_mois: heuresVersMinutes(e.target.value) ?? 0 })} /><span className="muted small">h / mois</span></div>
                    )}
                  </td>
                  <td>
                    <div className="chips">
                      {postes.map((po) => (
                        <button key={po.id} type="button" className={classes("chip", p.postes.includes(po.id) && "on")}
                          style={p.postes.includes(po.id) ? { background: po.couleur, borderColor: po.couleur } : undefined}
                          onClick={() => maj(i, { postes: basculer(p.postes, po.id), referent: p.postes.includes(po.id) ? p.referent.filter((x) => x !== po.id) : p.referent })}>{po.symbole}</button>
                      ))}
                    </div>
                  </td>
                  <td>
                    <div className="chips">
                      {postes.filter((po) => po.type === "accompagnement" && p.postes.includes(po.id)).map((po) => (
                        <button key={po.id} type="button" title={`Référent·e de ${po.symbole}`} className={classes("chip", p.referent.includes(po.id) && "on")}
                          style={p.referent.includes(po.id) ? { background: "#0f172a", borderColor: "#0f172a" } : undefined}
                          onClick={() => maj(i, { referent: basculer(p.referent, po.id) })}><Star size={10} /> {po.symbole}</button>
                      ))}
                    </div>
                  </td>
                  <td>{p.statut === "fixe" ? <div className="row gap-4"><input className="input input-sm num" style={{ width: 64 }} value={enHeures(p.solde)} onChange={(e) => maj(i, { solde: heuresVersMinutes(e.target.value) ?? 0 })} /><span className="muted small">h</span></div> : <span className="muted">—</span>}</td>
                  <td>
                    {p.statut === "remplacant" ? (
                      <div className="row gap-4">
                        <input className="input input-sm num" style={{ width: 64 }} value={enHeures(p.heures_annee)} onChange={(e) => maj(i, { heures_annee: heuresVersMinutes(e.target.value) ?? 0 })} />
                        <span className="muted small">h à fin</span>
                        <input className="input input-sm" type="month" style={{ width: 132 }} value={p.heures_annee_au} onChange={(e) => maj(i, { heures_annee_au: e.target.value })} />
                      </div>
                    ) : <span className="muted">—</span>}
                  </td>
                  <td><input className="input input-sm" type="date" style={{ width: 136 }} value={p.fin_contrat ?? ""} onChange={(e) => maj(i, { fin_contrat: e.target.value || null })} /></td>
                  <td>
                    <div className="row gap-4">
                      <button className={classes("btn btn-ghost icon-btn btn-sm", (Object.keys(p.preferences).length > 0 || p.remarques || p.jours_impossibles.length > 0) && "ok")} title="Particularités et remarques" onClick={() => setDetail(i)}><SlidersHorizontal size={15} /></button>
                      <button className="btn btn-ghost icon-btn btn-sm" title="Retirer" onClick={() => setGens((l) => l.filter((_, k) => k !== i))}><Trash2 size={15} /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="card-body col gap-12" style={{ borderTop: "1px solid var(--line)" }}>
          {erreur && <Alerte type="danger">{erreur}</Alerte>}
          <div className="row">
            <Bouton icone={<Plus size={16} />} onClick={() => setGens((l) => [...l, { ...nouvelle(), postes: postes.map((p) => p.id) }])}>Ajouter une personne</Bouton>
            <span className="muted small">Solde : repris de tipee, heures sup comprises (+ = en avance). Remplaçants : heures déjà faites depuis le 1er janvier, reprises de tipee.</span>
            <div className="grow" />
            {onRetour && <Bouton onClick={onRetour}>Retour</Bouton>}
            <Bouton variante="primary" chargement={charge} onClick={enregistrer}>{onSuivant ? "Suivant" : "Enregistrer"}</Bouton>
          </div>
        </div>
      </Carte>

      {coller && (
        <Modale titre="Coller la liste des noms" sous="Un nom par ligne : « Prénom Nom ». Les postes seront tous cochés ; décochez ensuite." onFermer={() => setColler(false)}
          pied={<><Bouton onClick={() => setColler(false)}>Annuler</Bouton><Bouton variante="primary" onClick={ajouterListe}>Ajouter {texte.split("\n").filter((l) => l.trim()).length} personne(s)</Bouton></>}>
          <textarea className="input" rows={12} style={{ width: "100%" }} autoFocus value={texte} onChange={(e) => setTexte(e.target.value)} placeholder={"Ana Berger\nBruno Costa\nLéa Perret"} />
        </Modale>
      )}
      {detail !== null && gens[detail] && (
        <Particularites personne={gens[detail]} autres={gens.filter((_, k) => k !== detail)} onFermer={() => setDetail(null)}
          onChange={(ch) => maj(detail, ch)} />
      )}
    </>
  );
}

function Particularites({ personne, autres, onFermer, onChange }: { personne: Personne; autres: Personne[]; onFermer: () => void; onChange: (ch: Partial<Personne>) => void }) {
  const pr = personne.preferences;
  const setPr = (ch: Partial<Preferences>) => {
    const n: Preferences = { ...pr, ...ch };
    (Object.keys(n) as (keyof Preferences)[]).forEach((k) => { if (n[k] === null || n[k] === undefined || n[k] === "" as never) delete n[k]; });
    onChange({ preferences: n });
  };
  const nombre = (v: string) => (v === "" ? null : Math.max(0, Number(v.replace(/\D/g, "")) || 0));
  return (
    <Modale titre={`Particularités de ${personne.prenom} ${personne.nom}`} sous="Tout est facultatif. Les règles de la maison s'appliquent quand une case est vide." onFermer={onFermer}
      pied={<Bouton variante="primary" onClick={onFermer}>Terminé</Bouton>}>
      <div className="col gap-16">
        <Champ label="Jours de la semaine jamais travaillés">
          <div className="chips">
            {JOURS_COURTS.map((j, k) => (
              <button key={j} type="button" className={classes("chip", personne.jours_impossibles.includes(k) && "on")}
                style={personne.jours_impossibles.includes(k) ? { background: "var(--ink-2)", borderColor: "var(--ink-2)" } : undefined}
                onClick={() => onChange({ jours_impossibles: personne.jours_impossibles.includes(k) ? personne.jours_impossibles.filter((x) => x !== k) : [...personne.jours_impossibles, k] })}>{j}</button>
            ))}
          </div>
        </Champ>
        <div className="grid-3">
          <Champ label="Jours d'affilée, au plus"><input className="input" inputMode="numeric" placeholder="règle de la maison" value={pr.max_affilee ?? ""} onChange={(e) => setPr({ max_affilee: nombre(e.target.value) })} /></Champ>
          <Champ label="Longues journées d'affilée"><input className="input" inputMode="numeric" placeholder="règle de la maison" value={pr.max_longs_affilee ?? ""} onChange={(e) => setPr({ max_longs_affilee: nombre(e.target.value) })} /></Champ>
          <Champ label="Week-ends par mois, au plus"><input className="input" inputMode="numeric" placeholder="règle de la maison" value={pr.weekends_max ?? ""} onChange={(e) => setPr({ weekends_max: nombre(e.target.value) })} /></Champ>
        </div>
        {personne.statut === "fixe" && (
          <Champ label="Marge heures sup (fait souvent des heures sup)" aide="Prévoir entre X et Y heures sous son dû, pour que ses heures sup la ramènent à zéro.">
            <div className="row">
              <span>entre</span><input className="input num" style={{ width: 70 }} value={pr.marge?.[0] ?? ""} onChange={(e) => { const v = nombre(e.target.value); setPr({ marge: v === null ? null : [v, Math.max(v, pr.marge?.[1] ?? v)] }); }} />
              <span>et</span><input className="input num" style={{ width: 70 }} value={pr.marge?.[1] ?? ""} onChange={(e) => { const v = nombre(e.target.value); setPr({ marge: v === null ? null : [Math.min(v, pr.marge?.[0] ?? v), v] }); }} />
              <span>heures sous son dû</span>
            </div>
          </Champ>
        )}
        <div className="grid-2">
          <Champ label="Après N longues journées, R jours de repos">
            <div className="row">
              <input className="input num" style={{ width: 64 }} placeholder="N" value={pr.bloc_repos?.jours ?? ""} onChange={(e) => { const v = nombre(e.target.value); setPr({ bloc_repos: v ? { jours: v, repos: pr.bloc_repos?.repos ?? 2 } : null }); }} />
              <span>puis</span>
              <input className="input num" style={{ width: 64 }} placeholder="R" value={pr.bloc_repos?.repos ?? ""} onChange={(e) => { const v = nombre(e.target.value); if (pr.bloc_repos) setPr({ bloc_repos: { ...pr.bloc_repos, repos: v ?? 1 } }); }} />
              <span>jours</span>
            </div>
          </Champ>
          <Champ label="Bloc de jours libres d'affilée">
            <div className="row">
              <input className="input num" style={{ width: 64 }} placeholder="N" value={pr.bloc_libre?.jours ?? ""} onChange={(e) => { const v = nombre(e.target.value); setPr({ bloc_libre: v ? { jours: v, fois: pr.bloc_libre?.fois ?? 1 } : null }); }} />
              <span>jours,</span>
              <input className="input num" style={{ width: 64 }} placeholder="X" value={pr.bloc_libre?.fois ?? ""} onChange={(e) => { const v = nombre(e.target.value); if (pr.bloc_libre) setPr({ bloc_libre: { ...pr.bloc_libre, fois: v ?? 1 } }); }} />
              <span>fois par mois</span>
            </div>
          </Champ>
        </div>
        <label className="check"><input type="checkbox" checked={pr.part_max === 100} onChange={(e) => setPr({ part_max: e.target.checked ? 100 : undefined })} />Peut faire très souvent le même accompagnement (sinon BDM varie : pas plus de 6 fois sur 10 le même)</label>
        <label className="check"><input type="checkbox" checked={!!pr.jamais_meme_poste_de_suite} onChange={(e) => setPr({ jamais_meme_poste_de_suite: e.target.checked || undefined })} />Jamais le même poste deux jours de suite</label>
        <Champ label="Mêmes jours qu'une autre personne (trajets)" aide="Souhait, tenu au mieux.">
          <select className="input" value={pr.memes_jours?.[0] ?? ""} onChange={(e) => setPr({ memes_jours: e.target.value ? [Number(e.target.value)] : undefined })}>
            <option value="">—</option>
            {autres.filter((a) => a.id).map((a) => <option key={a.id} value={a.id}>{a.prenom} {a.nom}</option>)}
          </select>
        </Champ>
        <Champ label="Remarques" aide="Jamais envoyées au calcul. Elles s'affichent en rappel pendant l'ajustement, à appliquer à la main. Aucune donnée de santé.">
          <textarea className="input" rows={3} value={personne.remarques} onChange={(e) => onChange({ remarques: e.target.value })} placeholder="Préfère les blocs, n'aime pas le dimanche…" />
          <div className="tiny muted mt-4">N'écrivez jamais rien sur la santé ni sur la vie privée. Seule la personne qui règle la maison lit ces remarques.</div>
        </Champ>
      </div>
    </Modale>
  );
}
