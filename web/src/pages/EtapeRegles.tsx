import { useState, type ReactNode } from "react";
import { ChevronDown, ChevronUp, Lock } from "lucide-react";
import { api } from "../api";
import { Bouton, Carte, Segment, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import type { Maison, Reglages } from "../types";
import { enHeures, heuresVersMinutes } from "../util";

const LOI = [
  ["11 h de repos de suite entre deux journées, nuits comprises", "CCT 3.12"],
  ["2 jours libres qui se suivent chaque semaine (48 h)", "CCT 3.12"],
  ["Au plus 5 jours de travail par semaine", "CCT 3.12"],
  ["Jamais 3 week-ends travaillés de suite", "CCT 3.12"],
  ["Dû du mois qui tient compte des fériés et des vacances", "CCT 3.11, 3.14"],
  ["Fériés vaudois + 1 jour fixé par l'employeur", "CCT 3.14"],
  ["Planning communiqué au moins 2 semaines à l'avance", "CCT 3.11 al. 6"],
];

/** Une question simple : une phrase, une petite explication, puis le choix. */
function Question({ titre, aide, children }: { titre: string; aide?: string; children: ReactNode }) {
  return (
    <div className="question">
      <div className="strong">{titre}</div>
      {aide && <div className="muted small">{aide}</div>}
      <div className="mt-8">{children}</div>
    </div>
  );
}

/** Des boutons pour choisir un nombre ; la valeur déjà enregistrée reste proposée même si elle sort du lot. */
function Nombre({ valeur, choix, onChange }: { valeur: number; choix: number[]; onChange: (v: number) => void }) {
  const tous = choix.includes(valeur) ? choix : [...choix, valeur].sort((a, b) => a - b);
  return <Segment valeur={valeur} onChange={onChange} options={tous.map((v) => ({ v, l: String(v) }))} />;
}

const JOUR_COURT = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi"];

const NOM_MOIS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"];

/** Les 12 mois à partir du premier mois de la maison, avec les dates du jour de colloque dans chacun. */
function moisColloque(premier: string, jourSemaine: number) {
  const auj = new Date();
  let [a, m] = /^\d{4}-\d{2}$/.test(premier) ? premier.split("-").map(Number) : [auj.getFullYear(), auj.getMonth() + 1];
  const sortie: { cle: string; nom: string; jours: string[] }[] = [];
  for (let k = 0; k < 12; k++) {
    const jours: string[] = [];
    const nb = new Date(a, m, 0).getDate();
    for (let d = 1; d <= nb; d++) {
      if ((new Date(a, m - 1, d).getDay() + 6) % 7 === jourSemaine) jours.push(`${a}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`);
    }
    sortie.push({ cle: `${a}-${m}`, nom: `${NOM_MOIS[m - 1]} ${a}`, jours });
    m += 1;
    if (m > 12) { m = 1; a += 1; }
  }
  return sortie;
}

export default function EtapeRegles({ onSuivant, onRetour }: { onSuivant?: () => void; onRetour?: () => void }) {
  const { maison, setMaison } = useMaison();
  const toast = useToast();
  const [r, setR] = useState<Reglages>({ ...maison.reglages });
  const [charge, setCharge] = useState(false);
  const [plus, setPlus] = useState(false);
  const maj = (ch: Partial<Reglages>) => setR((x) => ({ ...x, ...ch }));
  const nombre = (v: string, vide: number | null = null) => (v === "" ? vide : Math.max(0, Number(v.replace(/\D/g, "")) || 0));
  const colloque = (ch: Partial<Reglages["colloque"]>) => maj({ colloque: { ...r.colloque, ...ch } });

  async function enregistrer() {
    setCharge(true);
    try {
      const m = await api.put<Maison & { colloque_suivi?: { suivis: string[]; a_refaire: string[] } }>(`/maisons/${maison.id}`, { reglages: r });
      setMaison(m);
      const c = m.colloque_suivi;
      if (c && c.a_refaire.length) toast(`Règles enregistrées. À refaire pour suivre les nouveaux jours de colloque : ${c.a_refaire.join(", ")}.`, true);
      else if (c && c.suivis.length) toast(`Règles enregistrées. Colloque mis à jour dans : ${c.suivis.join(", ")}.`);
      else if (!onSuivant) toast("Règles enregistrées.");
      if (onSuivant) onSuivant();
    } catch (x) {
      toast((x as Error).message, true);
    }
    setCharge(false);
  }

  return (
    <div className="col gap-16">
      <div className="grid-2" style={{ alignItems: "start" }}>
        <Carte titre="Étage 1 : la loi (CCT sociale vaudoise)" actions={<span className="badge badge-neutre"><Lock size={11} /> toujours appliquée</span>} pad={false}>
          <table className="table"><tbody>
            {LOI.map(([t, a]) => <tr key={t}><td>{t}</td><td className="r muted small">{a}</td></tr>)}
            <tr><td>Remplaçants : 155 h × 12 = {enHeures(r.quota_annuel_remplacant)} h par année, au plus {enHeures(r.semaine_max_remplacant)} h par semaine</td><td className="r muted small">La Branche</td></tr>
          </tbody></table>
        </Carte>
        <Carte titre="Étage 2 : les règles de la maison">
          <div className="muted">Tout est déjà rempli. Si vous ne savez pas, laissez comme ça.</div>
          <Question titre="Combien de week-ends travaillés par mois, au maximum ?">
            <div className="row-wrap gap-24">
              <div className="row"><span className="label">Les fixes</span><Nombre valeur={r.weekends_max_fixe} choix={[1, 2, 3]} onChange={(v) => maj({ weekends_max_fixe: v })} /></div>
              <div className="row"><span className="label">Les remplaçants</span><Nombre valeur={r.weekends_max_remplacant} choix={[2, 3, 4]} onChange={(v) => maj({ weekends_max_remplacant: v })} /></div>
            </div>
          </Question>
          <Question titre="Combien de jours de travail à la suite, au maximum ?" aide="Après, la personne a au moins un jour libre.">
            <Nombre valeur={r.max_affilee_fixe} choix={[3, 4, 5]} onChange={(v) => maj({ max_affilee_fixe: v, max_affilee_remplacant: v })} />
          </Question>
          <Question titre="Quand il manque du monde, que préférez-vous ?" aide={(r.mode_cout ?? "equilibre") === "econome"
            ? "BDM évite l'intérim, qui coûte cher. Certains mois, une personne fait quelques heures de plus, et BDM lui en donne moins les mois suivants. Un fixe : au plus 16 h de plus dans un mois, et jamais plus de 24 h d'avance."
            : "Chacun fait ses heures chaque mois, sans dépasser. S'il manque du monde, BDM demande l'intérim."}>
            <Segment valeur={r.mode_cout ?? "equilibre"} onChange={(v) => maj({ mode_cout: v })}
              options={[{ v: "equilibre", l: "Des heures égales chaque mois" }, { v: "econome", l: "Le moins d'intérim possible" }]} />
          </Question>
          <Question titre="Quand quelqu'un est absent, à qui écrire ?" aide="BDM prépare le mail du besoin pour ces trois adresses. Il ne l'envoie jamais tout seul : vous le relisez et vous l'envoyez.">
            <div className="col gap-8" style={{ maxWidth: 420 }}>
              {([["interim", "L'intérim"], ["coordinateur", "Le coordinateur"], ["responsable", "Le responsable de la maison"]] as const).map(([k, l]) => (
                <label key={k} className="col gap-4"><span className="label">{l}</span>
                  <input className="input" type="email" placeholder="adresse e-mail" value={r.destinataires_absence?.[k] ?? ""}
                    onChange={(x) => maj({ destinataires_absence: { interim: "", coordinateur: "", responsable: "", ...(r.destinataires_absence ?? {}), [k]: x.target.value } })} />
                </label>
              ))}
            </div>
          </Question>
          <Question titre="Y a-t-il un colloque d'équipe chaque semaine ?" aide="Ce jour-là, l'appli met tous les fixes au travail.">
            <Segment valeur={r.colloque.actif ? 1 : 0} onChange={(v) => colloque({ actif: v === 1 })} options={[{ v: 0, l: "Non" }, { v: 1, l: "Oui" }]} />
            {r.colloque.actif && (
              <div className="col gap-12 mt-12">
                <div className="row-wrap"><span className="label">Quel jour ?</span>
                  <Segment valeur={r.colloque.jour_semaine} onChange={(v) => colloque({ jour_semaine: v })} options={JOUR_COURT.map((j, k) => ({ v: k, l: j }))} />
                </div>
                <div className="row-wrap"><span className="label">Sur quels postes ?</span>
                  <div className="chips">
                    {maison.postes.map((po) => {
                      const on = r.colloque.postes.includes(po.id);
                      return <button key={po.id} type="button" className={on ? "chip on" : "chip"} style={on ? { background: po.couleur, borderColor: po.couleur } : undefined}
                        onClick={() => colloque({ postes: on ? r.colloque.postes.filter((x) => x !== po.id) : [...r.colloque.postes, po.id] })}>{po.symbole}</button>;
                    })}
                  </div>
                </div>
                {r.colloque.postes.length === 0 && <div className="small muted">Choisissez au moins un poste, sinon le colloque n'est pas compté.</div>}
                <div className="col gap-8">
                  <div><span className="label">Quels jours dans l'année ?</span> <span className="muted small">Touchez un jour pour l'enlever ou le remettre. Un jour barré : pas de colloque.</span></div>
                  {moisColloque(maison.premier_mois, r.colloque.jour_semaine).map((mo) => {
                    const sans = r.colloque.sans_dates ?? [];
                    const gardes = mo.jours.filter((j) => !sans.includes(j)).length;
                    return (
                      <div key={mo.cle} className="row-wrap">
                        <span className="small strong" style={{ width: 130 }}>{mo.nom}</span>
                        <div className="chips">
                          {mo.jours.map((j) => {
                            const on = !sans.includes(j);
                            return <button key={j} type="button" className={on ? "chip on" : "chip"} style={on ? { background: "#134e4a", borderColor: "#134e4a", color: "#fff" } : { textDecoration: "line-through" }}
                              onClick={() => colloque({ sans_dates: on ? [...sans, j] : sans.filter((x) => x !== j) })}>{Number(j.slice(8))}</button>;
                          })}
                        </div>
                        <span className="muted small">{gardes === 0 ? "aucun colloque" : `${gardes} colloque${gardes > 1 ? "s" : ""}`}</span>
                      </div>
                    );
                  })}
                  <div className="muted small">Quand vous enregistrez, les mois déjà faits suivent tout seuls. Si un mois ne peut pas suivre sans faute, BDM vous le dit.</div>
                </div>
              </div>
            )}
          </Question>
        </Carte>
      </div>

      {plus && (
        <Carte titre="Plus de réglages" actions={<span className="muted small">Rien d'obligatoire. C'est déjà réglé comme dans la plupart des maisons.</span>}>
          <div className="grid-2 reglages-plus">
            <div className="col gap-12">
              <div className="label">Les week-ends</div>
              <label className="check"><input type="checkbox" checked={r.weekends_entiers} onChange={(e) => maj({ weekends_entiers: e.target.checked })} />Samedi et dimanche vont ensemble : on travaille les deux, ou aucun</label>
              <label className="check"><input type="checkbox" checked={r.meme_poste_weekend} onChange={(e) => maj({ meme_poste_weekend: e.target.checked })} />On garde le même poste le samedi et le dimanche</label>
              <div className="phrase">Pas plus de<input className="input mini" placeholder="–" value={r.fixes_max_weekend ?? ""} onChange={(e) => maj({ fixes_max_weekend: nombre(e.target.value) })} />fixes au travail le même week-end <span className="muted small">(vide : pas de limite)</span></div>

              <div className="label mt-12">Les journées</div>
              <div className="phrase">Pas plus de<input className="input mini" value={r.max_longs_affilee} onChange={(e) => maj({ max_longs_affilee: nombre(e.target.value, 3)! })} />longues journées à la suite <span className="muted small">(10 h et plus, nuits comprises)</span></div>
              <label className="check"><input type="checkbox" checked={r.variete} onChange={(e) => maj({ variete: e.target.checked })} />Chacun tourne entre ses postes, pour ne pas faire toujours le même</label>
              <div className="phrase">Pas plus de<input className="input mini" placeholder="–" value={r.interim_max_jour ?? ""} onChange={(e) => maj({ interim_max_jour: nombre(e.target.value) })} />cases « à remplacer » le même jour <span className="muted small">(vide : pas de limite)</span></div>
            </div>
            <div className="col gap-12">
              <div className="label">Les heures</div>
              <div className="phrase">Un fixe peut finir le mois jusqu'à<input className="input mini" value={enHeures(r.marge_basse)} onChange={(e) => maj({ marge_basse: heuresVersMinutes(e.target.value) ?? 0 })} />h sous ses heures</div>
              <div className="phrase">Une personne peut dépasser ses heures du mois de<input className="input mini" value={enHeures(r.tolerance_haute)} onChange={(e) => maj({ tolerance_haute: heuresVersMinutes(e.target.value) ?? 0 })} />h au plus</div>
              <label className="check"><input type="checkbox" checked={r.retour_solde} onChange={(e) => maj({ retour_solde: e.target.checked })} />Ramener peu à peu les soldes tipee vers zéro avant la fin de l'année ou du contrat</label>

              <div className="label mt-12">Les remplaçants</div>
              <div className="phrase">Un remplaçant peut dépasser son volume habituel de<input className="input mini" value={enHeures(r.depassement_volume_remplacant)} onChange={(e) => maj({ depassement_volume_remplacant: heuresVersMinutes(e.target.value) ?? 0 })} />h au plus</div>
              <div className="phrase">Une semaine de plus de {enHeures(r.semaine_max_remplacant)} h :
                <select className="input" style={{ width: "auto" }} value={r.semaine_mode_remplacant} onChange={(e) => maj({ semaine_mode_remplacant: e.target.value as Reglages["semaine_mode_remplacant"] })}>
                  <option value="alerte">permise, avec un avertissement</option>
                  <option value="moyenne2">permise si la semaine d'après rattrape</option>
                  <option value="strict">interdite</option>
                </select>
              </div>

              <div className="label mt-12">Le planning</div>
              <div className="phrase">Il est donné à l'équipe
                <Segment valeur={r.delai_communication_jours} onChange={(v) => maj({ delai_communication_jours: v })} options={[{ v: 14, l: "2 semaines" }, { v: 21, l: "3 semaines" }, { v: 28, l: "4 semaines" }]} />
                à l'avance <span className="muted small">(la CCT demande 2 semaines au moins)</span>
              </div>
            </div>
          </div>
        </Carte>
      )}

      <div className="row">
        <Bouton variante="ghost" icone={plus ? <ChevronUp size={15} /> : <ChevronDown size={15} />} onClick={() => setPlus(!plus)}>{plus ? "Cacher les autres réglages" : "Plus de réglages (facultatif)"}</Bouton>
        <div className="grow" />
        {onRetour && <Bouton onClick={onRetour}>Retour</Bouton>}
        <Bouton variante="primary" chargement={charge} onClick={enregistrer}>{onSuivant ? "Terminer" : "Enregistrer"}</Bouton>
      </div>
    </div>
  );
}
