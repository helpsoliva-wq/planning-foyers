import { useState } from "react";
import { api } from "../api";
import { Bouton, Carte, Champ, Segment, useToast } from "../components/ui";
import { useMaison } from "../contexte";
import type { Maison } from "../types";
import { hm } from "../util";

const SEMAINES = [
  { v: 2490, l: "41,5 h", d: "base de la CCT" },
  { v: 2550, l: "42,5 h", d: "+1 semaine de vacances" },
  { v: 2610, l: "43,5 h", d: "+2 semaines de vacances" },
  { v: 2670, l: "44,5 h", d: "+3 semaines de vacances" },
];

export function EtapeMaison({ onSuivant }: { onSuivant?: () => void }) {
  const { maison, setMaison } = useMaison();
  const toast = useToast();
  const [nom, setNom] = useState(maison.nom);
  const [semaine, setSemaine] = useState(maison.semaine_minutes);
  const [jourEmp, setJourEmp] = useState(maison.jour_employeur ?? "");
  const [premier, setPremier] = useState(maison.premier_mois);
  const [charge, setCharge] = useState(false);
  const an = Number((premier || "").slice(0, 4)) || new Date().getFullYear();

  async function enregistrer() {
    if (jourEmp) {
      const d = new Date(jourEmp);
      const ok = (d.getMonth() === 11 && d.getDate() >= 20) || (d.getMonth() === 0 && d.getDate() <= 6);
      if (!ok) { toast("Le jour fixé par l'employeur doit être entre le 20 décembre et le 6 janvier.", true); return; }
    }
    setCharge(true);
    try {
      const m = await api.put<Maison>(`/maisons/${maison.id}`, { nom, semaine_minutes: semaine, jour_employeur: jourEmp || null, premier_mois: premier });
      setMaison(m);
      if (onSuivant) onSuivant(); else toast("Enregistré.");
    } catch (x) {
      toast((x as Error).message, true);
    }
    setCharge(false);
  }

  const feries = maison.feries.filter((f) => f.date.startsWith(String(an)));
  return (
    <div className="grid-2" style={{ alignItems: "start" }}>
      <Carte titre="La maison">
        <div className="col gap-16">
          <Champ label="Nom de la maison"><input className="input" value={nom} onChange={(e) => setNom(e.target.value)} /></Champ>
          <Champ label="Canton" aide="Les fériés vaudois de la CCT sont intégrés et calculés par programme."><input className="input" value="Vaud" disabled /></Champ>
          <Champ label="Horaire de la semaine pour un 100 %" aide={`Valeur d'une journée : ${hm(Math.round(semaine / 5))} (CCT art. 3.11 al. 4).`}>
            <div className="row-wrap">
              <Segment valeur={semaine} onChange={setSemaine} options={SEMAINES.map((s) => ({ v: s.v, l: s.l }))} />
              <span className="muted small">{SEMAINES.find((s) => s.v === semaine)?.d}</span>
            </div>
          </Champ>
          <div className="grid-2">
            <Champ label="Jour de congé fixé par l'employeur" aide="Entre le 20 décembre et le 6 janvier.">
              <input className="input" type="date" value={jourEmp} onChange={(e) => setJourEmp(e.target.value)} />
            </Champ>
            <Champ label="Premier mois à planifier"><input className="input" type="month" value={premier} onChange={(e) => setPremier(e.target.value)} /></Champ>
          </div>
          <div className="row"><div className="grow" /><Bouton variante="primary" chargement={charge} onClick={enregistrer}>{onSuivant ? "Suivant" : "Enregistrer"}</Bouton></div>
        </div>
      </Carte>
      <Carte titre={`Jours fériés ${an}`} actions={<span className="muted small">à vérifier</span>} pad={false}>
        <table className="table">
          <tbody>
            {feries.map((f) => {
              const d = new Date(f.date + "T12:00:00");
              return (
                <tr key={f.date}>
                  <td className="num" style={{ width: 150 }}>{d.toLocaleDateString("fr-CH", { weekday: "short", day: "numeric", month: "long" })}</td>
                  <td>{f.nom}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Carte>
    </div>
  );
}
