import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Barre, Carte } from "../../components/ui";
import type { EtatMois } from "../../types";
import { classes, hm } from "../../util";

export default function Heures({ e }: { e: EtatMois }) {
  const [ouvert, setOuvert] = useState<number | null>(null);
  const fixes = e.lignes.filter((l) => l.statut === "fixe");
  const remp = e.lignes.filter((l) => l.statut === "remplacant");
  return (
    <div className="col gap-16">
      <Carte titre="Fixes" pad={false}>
        <table className="table">
          <thead><tr><th /><th>Personne</th><th className="r">Prévu</th><th className="r">Dû</th><th className="r">Objectif</th><th className="r">Écart au dû</th><th className="r">Solde tipee</th><th className="r">Solde fin de mois</th><th className="r">Week-ends</th></tr></thead>
          <tbody>
            {fixes.map((l) => (
              <Fragment key={l.id}>
                <tr style={{ cursor: "pointer" }} onClick={() => setOuvert(ouvert === l.id ? null : l.id)}>
                  <td style={{ width: 24 }}>{ouvert === l.id ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td>
                  <td><span className="strong">{l.nom}</span> <span className="muted small">{l.taux} %</span></td>
                  <td className="r num strong">{hm(l.prevu)}</td>
                  <td className="r num">{hm(l.du)}</td>
                  <td className="r num muted">{hm(l.cible)}</td>
                  <td className={classes("r num", Math.abs(l.ecart ?? 0) <= 60 ? "ecart-ok" : (l.ecart ?? 0) > 0 ? "ecart-pos" : "ecart-neg")}>{hm(l.ecart ?? 0, true)}</td>
                  <td className="r num muted">{hm(l.solde ?? 0, true)}</td>
                  <td className="r num">{hm(l.solde_fin ?? 0, true)}</td>
                  <td className="r num">{l.weekends}</td>
                </tr>
                {ouvert === l.id && (
                  <tr><td /><td colSpan={8} style={{ background: "var(--surface-2)" }}>
                    <div className="small"><strong>Prévu :</strong> {l.detail}</div>
                    {l.objectif_detail.map((d) => <div key={d} className="small muted">{d}</div>)}
                    <div className="small muted">Zone visée : {hm(l.fenetre[0])} à {hm(l.fenetre[1])} · jamais au-dessus de {hm(l.maximum)}</div>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </Carte>
      {remp.length > 0 && (
        <Carte titre="Remplaçants" pad={false}>
          <table className="table">
            <thead><tr><th>Personne</th><th className="r">Prévu</th><th className="r">Volume voulu</th><th className="r">Semaine la plus chargée</th><th style={{ width: 260 }}>Quota de l'année après ce mois</th><th className="r">Rythme possible</th></tr></thead>
            <tbody>
              {remp.map((l) => {
                const quota = l.quota_annuel ?? 0, apres = l.quota_apres ?? 0;
                const fait = quota - apres;
                const sem = Math.max(0, ...Object.values(l.semaines));
                return (
                  <tr key={l.id}>
                    <td className="strong">{l.nom}</td>
                    <td className="r num strong">{hm(l.prevu)}</td>
                    <td className="r num">{hm(l.volume ?? 0)}</td>
                    <td className={classes("r num", sem > 3000 && "danger")}>{hm(sem)}</td>
                    <td><div className="row"><div className="grow"><Barre fraction={fait / Math.max(1, quota)} type={apres < 70 * 60 ? "danger" : apres < 160 * 60 ? "warn" : undefined} /></div><span className="num small">reste {hm(apres)}</span></div></td>
                    <td className="r num muted">{hm(l.rythme ?? 0)} / mois</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Carte>
      )}
    </div>
  );
}
