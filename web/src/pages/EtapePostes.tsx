import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api } from "../api";
import { Alerte, Bouton, Carte, ChampHeure, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import type { Maison, Poste } from "../types";
import { JOURS_COURTS, hm } from "../util";

const COULEURS = ["#2563eb", "#059669", "#d97706", "#7c3aed", "#db2777", "#0891b2", "#65a30d", "#dc2626", "#4f46e5", "#0d9488", "#ca8a04", "#9333ea"];

function nouveau(i: number): Poste {
  return { symbole: "", description: "", debut: 7 * 60, fin: 20 * 60, pause: 60, type: "accompagnement", besoin: [1, 1, 1, 1, 1, 1, 1], besoin_ferie: null, interim: "permis", couleur: COULEURS[i % COULEURS.length] };
}

export default function EtapePostes({ onSuivant, onRetour }: { onSuivant?: () => void; onRetour?: () => void }) {
  const { maison, setMaison } = useMaison();
  const toast = useToast();
  const [postes, setPostes] = useState<Poste[]>(maison.postes.length ? maison.postes.map((p) => ({ ...p })) : [nouveau(0)]);
  const [charge, setCharge] = useState(false);
  const [erreur, setErreur] = useState("");

  // Un poste repris d'un planning collé porte « Horaire à vérifier » : la mention part dès qu'on règle son horaire.
  const maj = (i: number, ch: Partial<Poste>) => setPostes((l) => l.map((p, k) => {
    if (k !== i) return p;
    const regle = ("debut" in ch || "fin" in ch || "pause" in ch) && p.description === "Horaire à vérifier";
    return { ...p, ...ch, ...(regle ? { description: "" } : {}) };
  }));

  async function enregistrer() {
    setErreur("");
    setCharge(true);
    try {
      const m = await api.put<Maison>(`/maisons/${maison.id}/postes`, postes);
      setMaison(m);
      setPostes(m.postes.map((p) => ({ ...p })));
      if (onSuivant) onSuivant(); else toast("Postes enregistrés.");
    } catch (x) {
      setErreur((x as Error).message);
    }
    setCharge(false);
  }

  return (
    <Carte titre="Les postes" actions={<span className="muted small">Exemple : « AB 07:00 → 20:00, pause 1 h = 12 h »</span>} pad={false}>
      <div style={{ overflowX: "auto" }}>
        <table className="table table-saisie">
          <thead>
            <tr>
              <th>Symbole</th><th>Description</th><th>Début</th><th>Fin</th><th>Pause</th><th className="r">Heures</th><th>Type</th>
              <th>Il en faut (lu → di, férié)</th><th>Intérim, et si absent</th><th />
            </tr>
          </thead>
          <tbody>
            {postes.map((p, i) => {
              const fin = p.fin <= p.debut ? p.fin + 1440 : p.fin;
              const compte = fin - p.debut - p.pause;
              return (
                <tr key={p.id ?? `n${i}`}>
                  <td>
                    <div className="row gap-4">
                      <input type="color" value={p.couleur || COULEURS[i % 12]} onChange={(e) => maj(i, { couleur: e.target.value })} style={{ width: 24, height: 24, border: 0, padding: 0, background: "none", cursor: "pointer" }} title="Couleur" />
                      <input className="input input-sm" style={{ width: 78, fontWeight: 650 }} value={p.symbole} placeholder="AB" maxLength={20} onChange={(e) => maj(i, { symbole: e.target.value })} />
                    </div>
                  </td>
                  <td><input className="input input-sm" style={{ width: 150 }} value={p.description} placeholder="facultatif" onChange={(e) => maj(i, { description: e.target.value })} /></td>
                  <td><ChampHeure minutes={p.debut} onChange={(v) => maj(i, { debut: v })} /></td>
                  <td>
                    <div className="row gap-4">
                      <ChampHeure minutes={p.fin} onChange={(v) => maj(i, { fin: v })} />
                      {fin >= 1440 && <span className="badge badge-info">+1</span>}
                    </div>
                  </td>
                  <td>
                    <select className="input input-sm" value={p.pause} onChange={(e) => maj(i, { pause: Number(e.target.value) })}>
                      {[0, 15, 30, 45, 60, 75, 90, 120].map((v) => <option key={v} value={v}>{v === 0 ? "aucune" : hm(v)}</option>)}
                    </select>
                  </td>
                  <td className="r num strong" style={{ whiteSpace: "nowrap", color: compte <= 0 ? "var(--danger)" : undefined }}>{hm(compte)}</td>
                  <td>
                    <select className="input input-sm" value={p.type} onChange={(e) => maj(i, { type: e.target.value as Poste["type"] })}>
                      <option value="accompagnement">Accompagnement</option>
                      <option value="court">Journée courte</option>
                      <option value="nuit">Nuit</option>
                    </select>
                  </td>
                  <td>
                    <div className="jours-besoin">
                      {JOURS_COURTS.map((j) => <div key={j} className="t">{j}</div>)}<div className="t">Fér.</div>
                      {p.besoin.map((b, k) => (
                        <input key={k} className="input input-sm" inputMode="numeric" value={b} onChange={(e) => maj(i, { besoin: p.besoin.map((x, kk) => (kk === k ? Math.max(0, Number(e.target.value.replace(/\D/g, "")) || 0) : x)) })} />
                      ))}
                      <input className="input input-sm" inputMode="numeric" placeholder="=" title="Vide : comme le jour de la semaine" value={p.besoin_ferie ?? ""} onChange={(e) => maj(i, { besoin_ferie: e.target.value === "" ? null : Math.max(0, Number(e.target.value.replace(/\D/g, "")) || 0) })} />
                    </div>
                  </td>
                  <td>
                    <div className="col gap-4">
                      <select className="input input-sm" value={p.interim} onChange={(e) => maj(i, { interim: e.target.value as Poste["interim"] })}>
                        <option value="permis">Permis</option>
                        <option value="jamais">Jamais</option>
                        <option value="vide_permis">Peut rester vide</option>
                      </select>
                      <select className="input input-sm" title="Quand la personne prévue est absente" value={(p.remplace ?? p.type !== "court") ? "oui" : "non"} onChange={(e) => maj(i, { remplace: e.target.value === "oui" })}>
                        <option value="oui">Absent : on remplace</option>
                        <option value="non">Absent : reste vide</option>
                      </select>
                    </div>
                  </td>
                  <td><button className="btn btn-ghost icon-btn btn-sm" title="Retirer" onClick={() => setPostes((l) => l.filter((_, k) => k !== i))}><Trash2 size={15} /></button></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="card-body col gap-12" style={{ borderTop: "1px solid var(--line)" }}>
        {erreur && <Alerte type="danger">{erreur}</Alerte>}
        <div className="row">
          <Bouton icone={<Plus size={16} />} onClick={() => setPostes((l) => [...l, nouveau(l.length)])}>Ajouter un poste</Bouton>
          <span className="muted small">« Jamais » : un poste qu'on ne confie jamais à l'intérim (il est couvert avant tout le reste). « Peut rester vide » : un renfort ou une journée d'admin. « Absent : reste vide » : si la personne est absente, on ne la remplace pas sur ce poste (VOD, admin, colloque).</span>
          <div className="grow" />
          {onRetour && <Bouton onClick={onRetour}>Retour</Bouton>}
          <Bouton variante="primary" chargement={charge} onClick={enregistrer}>{onSuivant ? "Suivant" : "Enregistrer"}</Bouton>
        </div>
      </div>
    </Carte>
  );
}
