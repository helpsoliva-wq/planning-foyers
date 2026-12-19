import { useState } from "react";
import { ArrowDown, ArrowUp, Lock } from "lucide-react";
import { api } from "../api";
import { Bouton, Carte, Champ, Segment, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import type { Maison, Reglages } from "../types";
import { JOURS, enHeures, heuresVersMinutes } from "../util";

const LOI = [
  ["11 h de repos de suite entre deux journées, nuits comprises", "CCT 3.12"],
  ["2 jours libres qui se suivent chaque semaine (48 h)", "CCT 3.12"],
  ["Au plus 5 jours de travail par semaine", "CCT 3.12"],
  ["Jamais 3 week-ends travaillés de suite", "CCT 3.12"],
  ["Dû du mois qui tient compte des fériés et des vacances", "CCT 3.11, 3.14"],
  ["Fériés vaudois + 1 jour fixé par l'employeur", "CCT 3.14"],
  ["Planning communiqué au moins 2 semaines à l'avance", "CCT 3.11 al. 6"],
];

const NOMS_PRIORITES: Record<string, string> = {
  jamais_interim: "Aucun intérim sur les postes « jamais en intérim »",
  interim: "Le moins d'intérim possible",
  interim_reparti: "Intérim réparti, moins le week-end et les fériés",
  heures: "Heures de chacun au plus près de son objectif",
  weekends: "Week-ends répartis",
  repos_isoles: "Le moins de jours de repos isolés",
  variete: "Variété des postes",
  preferences: "Préférences personnelles",
};

export default function EtapeRegles({ onSuivant, onRetour }: { onSuivant?: () => void; onRetour?: () => void }) {
  const { maison, setMaison } = useMaison();
  const toast = useToast();
  const [r, setR] = useState<Reglages>({ ...maison.reglages });
  const [prio, setPrio] = useState<string[]>([...maison.priorites]);
  const [charge, setCharge] = useState(false);
  const maj = (ch: Partial<Reglages>) => setR((x) => ({ ...x, ...ch }));
  const nombre = (v: string, vide: number | null = null) => (v === "" ? vide : Math.max(0, Number(v.replace(/\D/g, "")) || 0));

  async function enregistrer() {
    setCharge(true);
    try {
      const m = await api.put<Maison>(`/maisons/${maison.id}`, { reglages: r, priorites: prio });
      setMaison(m);
      if (onSuivant) onSuivant(); else toast("Règles enregistrées.");
    } catch (x) {
      toast((x as Error).message, true);
    }
    setCharge(false);
  }

  const bouger = (i: number, d: number) => setPrio((l) => { const n = [...l]; [n[i], n[i + d]] = [n[i + d], n[i]]; return n; });
  return (
    <div className="col gap-16">
      <div className="grid-2" style={{ alignItems: "start" }}>
        <Carte titre="Étage 1 : la loi (CCT sociale vaudoise)" actions={<span className="badge badge-neutre"><Lock size={11} /> toujours appliquée</span>} pad={false}>
          <table className="table"><tbody>
            {LOI.map(([t, a]) => <tr key={t}><td>{t}</td><td className="r muted small">{a}</td></tr>)}
            <tr><td>Remplaçants : 155 h × 12 = {enHeures(r.quota_annuel_remplacant)} h par année, au plus {enHeures(r.semaine_max_remplacant)} h par semaine</td><td className="r muted small">La Branche</td></tr>
          </tbody></table>
        </Carte>
        <Carte titre="Ordre des priorités" actions={<span className="muted small">Le moteur ne sacrifie jamais une ligne pour gagner sur une ligne plus basse</span>} pad={false}>
          <table className="table"><tbody>
            {prio.map((k, i) => (
              <tr key={k}>
                <td className="num muted" style={{ width: 28 }}>{i + 1}</td>
                <td>{NOMS_PRIORITES[k]}</td>
                <td className="r" style={{ width: 80 }}>
                  <button className="btn btn-ghost icon-btn btn-sm" disabled={i === 0} onClick={() => bouger(i, -1)} aria-label="Monter"><ArrowUp size={14} /></button>
                  <button className="btn btn-ghost icon-btn btn-sm" disabled={i === prio.length - 1} onClick={() => bouger(i, 1)} aria-label="Descendre"><ArrowDown size={14} /></button>
                </td>
              </tr>
            ))}
          </tbody></table>
        </Carte>
      </div>
      <Carte titre="Étage 2 : les règles de la maison">
        <div className="grid-4">
          <Champ label="Week-ends par mois, au plus (fixes)"><input className="input num" value={r.weekends_max_fixe} onChange={(e) => maj({ weekends_max_fixe: nombre(e.target.value, 0)! })} /></Champ>
          <Champ label="Week-ends par mois, au plus (remplaçants)"><input className="input num" value={r.weekends_max_remplacant} onChange={(e) => maj({ weekends_max_remplacant: nombre(e.target.value, 0)! })} /></Champ>
          <Champ label="Jours d'affilée, au plus (fixes)"><input className="input num" value={r.max_affilee_fixe} onChange={(e) => maj({ max_affilee_fixe: nombre(e.target.value, 5)! })} /></Champ>
          <Champ label="Jours d'affilée, au plus (remplaçants)"><input className="input num" value={r.max_affilee_remplacant} onChange={(e) => maj({ max_affilee_remplacant: nombre(e.target.value, 5)! })} /></Champ>
          <Champ label="Longues journées d'affilée, au plus" aide="10 h et plus, nuits comprises."><input className="input num" value={r.max_longs_affilee} onChange={(e) => maj({ max_longs_affilee: nombre(e.target.value, 3)! })} /></Champ>
          <Champ label="Intérim le même jour, au plus" aide="Souhaité. Vide : pas de limite."><input className="input num" value={r.interim_max_jour ?? ""} onChange={(e) => maj({ interim_max_jour: nombre(e.target.value) })} /></Champ>
          <Champ label="Fixes au travail le même week-end, au plus" aide="Souhaité. Vide : pas de limite."><input className="input num" value={r.fixes_max_weekend ?? ""} onChange={(e) => maj({ fixes_max_weekend: nombre(e.target.value) })} /></Champ>
          <Champ label="Un fixe peut finir sous son objectif de" aide="Sans pénalité, en heures."><input className="input num" value={enHeures(r.marge_basse)} onChange={(e) => maj({ marge_basse: heuresVersMinutes(e.target.value) ?? 0 })} /></Champ>
          <Champ label="Remplaçant : au-dessus de son volume habituel, au plus" aide="En heures."><input className="input num" value={enHeures(r.depassement_volume_remplacant)} onChange={(e) => maj({ depassement_volume_remplacant: heuresVersMinutes(e.target.value) ?? 0 })} /></Champ>
          <Champ label="Personne au-dessus de son dû, au plus" aide="0 = jamais au-dessus de son « À faire »."><input className="input num" value={enHeures(r.tolerance_haute)} onChange={(e) => maj({ tolerance_haute: heuresVersMinutes(e.target.value) ?? 0 })} /></Champ>
          <Champ label="Les 50 h des remplaçants">
            <select className="input" value={r.semaine_mode_remplacant} onChange={(e) => maj({ semaine_mode_remplacant: e.target.value as Reglages["semaine_mode_remplacant"] })}>
              <option value="strict">Chaque semaine (strict)</option>
              <option value="moyenne2">En moyenne sur 2 semaines</option>
              <option value="alerte">Simple avertissement</option>
            </select>
          </Champ>
        </div>
        <div className="row-wrap gap-24 mt-16">
          <label className="check"><input type="checkbox" checked={r.weekends_entiers} onChange={(e) => maj({ weekends_entiers: e.target.checked })} />Samedi et dimanche toujours ensemble</label>
          <label className="check"><input type="checkbox" checked={r.meme_poste_weekend} onChange={(e) => maj({ meme_poste_weekend: e.target.checked })} />Même poste le samedi et le dimanche</label>
          <label className="check"><input type="checkbox" checked={r.variete} onChange={(e) => maj({ variete: e.target.checked })} />Tourner entre ses postes</label>
          <label className="check"><input type="checkbox" checked={r.retour_solde} onChange={(e) => maj({ retour_solde: e.target.checked })} />Ramener les soldes tipee vers zéro avant la fin d'année ou de contrat</label>
        </div>
        <div className="card mt-16" style={{ padding: 14, background: "var(--surface-2)" }}>
          <label className="check strong"><input type="checkbox" checked={r.colloque.actif} onChange={(e) => maj({ colloque: { ...r.colloque, actif: e.target.checked } })} />Colloque : tous les fixes sont là ce jour-là</label>
          {r.colloque.actif && (
            <div className="row-wrap gap-16 mt-12">
              <Champ label="Jour">
                <select className="input" value={r.colloque.jour_semaine} onChange={(e) => maj({ colloque: { ...r.colloque, jour_semaine: Number(e.target.value) } })}>
                  {JOURS.slice(0, 5).map((j, k) => <option key={j} value={k}>{j}</option>)}
                </select>
              </Champ>
              <Champ label="Sur l'un de ces postes">
                <div className="chips">
                  {maison.postes.map((po) => {
                    const on = r.colloque.postes.includes(po.id);
                    return <button key={po.id} type="button" className={on ? "chip on" : "chip"} style={on ? { background: po.couleur, borderColor: po.couleur } : undefined}
                      onClick={() => maj({ colloque: { ...r.colloque, postes: on ? r.colloque.postes.filter((x) => x !== po.id) : [...r.colloque.postes, po.id] } })}>{po.symbole}</button>;
                  })}
                </div>
              </Champ>
            </div>
          )}
        </div>
        <div className="row mt-16">
          <Champ label="Délai pour communiquer le planning">
            <Segment valeur={r.delai_communication_jours} onChange={(v) => maj({ delai_communication_jours: v })} options={[{ v: 14, l: "2 semaines (CCT)" }, { v: 21, l: "3 semaines" }, { v: 28, l: "4 semaines" }]} />
          </Champ>
          <div className="grow" />
          {onRetour && <Bouton onClick={onRetour}>Retour</Bouton>}
          <Bouton variante="primary" chargement={charge} onClick={enregistrer}>{onSuivant ? "Terminer" : "Enregistrer"}</Bouton>
        </div>
      </Carte>
    </div>
  );
}
