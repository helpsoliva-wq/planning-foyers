import { useState } from "react";
import { CalendarRange } from "lucide-react";
import { api } from "../../api";
import { Alerte, Bouton, Carte, Champ, Modale, useToast } from "../../components/ui";
import type { EtatMois, Ligne } from "../../types";
import { enHeures, heuresVersMinutes, hm } from "../../util";
import { ChoixJours } from "./Modifications";

type Saisie = { vacances: number[]; absences: number[]; solde?: number | null; heures_annee?: number | null };

function texteJours(j: number[]): string {
  if (!j.length) return "—";
  const blocs: string[] = [];
  let a = j[0], p = j[0];
  for (const x of [...j.slice(1), Infinity]) {
    if (x === p + 1) { p = x; continue; }
    blocs.push(a === p ? `${a}` : `${a}–${p}`);
    a = p = x;
  }
  return blocs.join(", ");
}

export default function SaisiesMois({ e, base, onEtat }: { e: EtatMois; base: string; onEtat: (x: EtatMois) => void }) {
  const toast = useToast();
  const [aFaire, setAFaire] = useState(e.mois.a_faire_saisi ? enHeures(e.mois.a_faire_100) : "");
  const [saisies, setSaisies] = useState<Record<number, Saisie>>(() =>
    Object.fromEntries(e.lignes.map((l) => [l.id, { vacances: l.vacances, absences: l.absences }])));
  const [choix, setChoix] = useState<{ ligne: Ligne; champ: "vacances" | "absences" } | null>(null);
  const [charge, setCharge] = useState(false);
  const maj = (id: number, ch: Partial<Saisie>) => setSaisies((s) => ({ ...s, [id]: { ...s[id], ...ch } }));

  async function enregistrer() {
    setCharge(true);
    try {
      const x = await api.put<EtatMois>(`${base}/saisies`, { a_faire_100: aFaire === "" ? null : heuresVersMinutes(aFaire), saisies });
      onEtat(x);
      toast("Compteurs et absences enregistrés.");
    } catch (x) { toast((x as Error).message, true); }
    setCharge(false);
  }

  return (
    <div className="col gap-16">
      <Carte titre="1. Les compteurs de tipee">
        <div className="row-wrap gap-24" style={{ alignItems: "flex-end" }}>
          <Champ label="« À faire » d'un 100 % ce mois (tipee)" aide={`Vide : calculé par l'appli, ${hm(e.mois.a_faire_calcule)} (jours ouvrés non fériés × valeur d'une journée).`}>
            <div className="row gap-4"><input className="input num" style={{ width: 110 }} value={aFaire} placeholder={enHeures(e.mois.a_faire_calcule)} onChange={(x) => setAFaire(x.target.value)} /><span className="muted">h</span></div>
          </Champ>
          <p className="muted small grow" style={{ maxWidth: 520 }}>C'est ce qui garde l'appli alignée sur tipee, qui reste la référence. Le dû de chacun = ce chiffre × son taux, moins ses vacances.</p>
        </div>
      </Carte>
      <Carte titre="2. Vacances, absences connues et compteurs de chacun" pad={false}>
        <table className="table">
          <thead><tr><th>Personne</th><th>Vacances</th><th>Absences connues</th><th className="r">Solde tipee</th><th className="r">Heures depuis le 1er janv. (fin du mois d'avant)</th><th className="r">Dû / objectif</th></tr></thead>
          <tbody>
            {e.lignes.map((l) => {
              const s = saisies[l.id];
              return (
                <tr key={l.id}>
                  <td><div className="strong">{l.nom}</div><div className="tiny muted">{l.statut === "fixe" ? `Fixe ${l.taux} %` : "Remplaçant"}</div></td>
                  <td><button className="btn btn-sm" onClick={() => setChoix({ ligne: l, champ: "vacances" })}><CalendarRange size={14} />{texteJours(s.vacances)}</button></td>
                  <td><button className="btn btn-sm" onClick={() => setChoix({ ligne: l, champ: "absences" })}><CalendarRange size={14} />{texteJours(s.absences)}</button></td>
                  <td className="r">{l.statut === "fixe" ? <input className="input input-sm num" style={{ width: 80 }} placeholder={enHeures(l.solde ?? 0)} value={s.solde == null ? "" : enHeures(s.solde)} onChange={(x) => maj(l.id, { solde: x.target.value === "" ? null : heuresVersMinutes(x.target.value) })} /> : <span className="muted">—</span>}</td>
                  <td className="r">{l.statut === "remplacant" ? <input className="input input-sm num" style={{ width: 90 }} placeholder={enHeures((l.quota_annuel ?? 0) - (l.quota_reste ?? 0))} value={s.heures_annee == null ? "" : enHeures(s.heures_annee)} onChange={(x) => maj(l.id, { heures_annee: x.target.value === "" ? null : heuresVersMinutes(x.target.value) })} /> : <span className="muted">—</span>}</td>
                  <td className="r num small">{l.statut === "fixe" ? `${hm(l.du)} / ${hm(l.cible)}` : `voulu ${hm(l.volume ?? 0)}`}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="card-body row" style={{ borderTop: "1px solid var(--line)" }}>
          <span className="muted small grow">Un champ vide reprend le chiffre de la fiche ou du mois d'avant. Une absence n'a jamais de motif.</span>
          <Bouton variante="primary" chargement={charge} onClick={enregistrer}>Enregistrer</Bouton>
        </div>
      </Carte>
      {e.mois.a_un_plan && <Alerte type="info">Après un changement ici, relancez « Recalculer » : les cases bloquées sont gardées.</Alerte>}
      {choix && (
        <Modale titre={`${choix.champ === "vacances" ? "Vacances" : "Absences connues"} de ${choix.ligne.nom}`} onFermer={() => setChoix(null)}
          pied={<Bouton variante="primary" onClick={() => setChoix(null)}>OK</Bouton>}>
          <ChoixJours e={e} valeur={saisies[choix.ligne.id][choix.champ]} onChange={(v) => maj(choix.ligne.id, { [choix.champ]: v })} />
        </Modale>
      )}
    </div>
  );
}
