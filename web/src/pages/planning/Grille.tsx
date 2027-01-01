import { Fragment, useMemo } from "react";
import { Lock } from "lucide-react";
import type { EtatMois } from "../../types";
import { classes, couleurTexte, hm } from "../../util";

export type Selection = { type: "case"; personne: number; jour: number } | { type: "manque"; poste: number; jour: number } | null;

export default function Grille({ e, selection, onChoisir, maisonNom }: { e: EtatMois; selection: Selection; onChoisir: (s: Selection) => void; maisonNom: string }) {
  const postes = useMemo(() => new Map(e.postes.map((p) => [p.id, p])), [e.postes]);
  const cases = useMemo(() => {
    const m = new Map<string, EtatMois["cases"][number]>();
    e.cases.forEach((c) => m.set(`${c.personne}-${c.jour}`, c));
    return m;
  }, [e.cases]);
  const verrous = useMemo(() => new Set(e.verrous.map((v) => `${v.personne}-${v.jour}`)), [e.verrous]);
  const fautes = useMemo(() => {
    const m = new Map<string, string[]>();
    e.fautes.forEach((f) => {
      if (f.personne !== null && f.jour !== null) {
        const k = `${f.personne}-${f.jour}`;
        m.set(k, [...(m.get(k) ?? []), f.texte]);
      }
    });
    return m;
  }, [e.fautes]);
  const manques = useMemo(() => {
    const m = new Map<string, number>();
    e.manques.forEach((x) => m.set(`${x.poste}-${x.jour}`, x.nombre));
    return m;
  }, [e.manques]);
  const groupes = [
    { t: "Fixes", l: e.lignes.filter((l) => l.statut === "fixe") },
    { t: "Remplaçants", l: e.lignes.filter((l) => l.statut === "remplacant") },
  ].filter((g) => g.l.length);
  const postesInterim = e.postes.filter((p) => e.manques.some((m) => m.poste === p.id));
  const colJour = (j: EtatMois["jours"][number]) => classes(j.weekend && "we", j.ferie && "fe");
  const nbCols = e.jours.length + 2;
  const largeur = Math.max(44, 14 + 7.5 * Math.max(...e.postes.map((p) => p.symbole.length), 3));

  return (
    <>
      <div className="impression"><strong>{maisonNom}</strong> · Planning de {e.mois.nom} · {e.mois.etat === "valide" ? "validé" : "brouillon"} · {e.fautes.length === 0 ? "0 faute CCT" : `${e.fautes.length} faute(s)`}</div>
      <div className="grille-wrap">
        <table className="grille">
          <thead>
            <tr>
              <th className="nom"><span className="small">{e.lignes.length} personnes</span></th>
              {e.jours.map((j) => (
                <th key={j.jour} className={colJour(j)} title={j.ferie ?? undefined} style={{ minWidth: largeur }}>
                  <div className="j">{j.court}</div><div className="d">{j.jour}</div>
                </th>
              ))}
              <th className="tot"><span className="small">Prévu / dû</span></th>
            </tr>
          </thead>
          <tbody>
            {groupes.map((g) => (
              <Fragment key={g.t}>
                <tr className="section-ligne"><td className="nom" style={{ background: "var(--surface-2)" }}>{g.t}</td><td colSpan={nbCols - 1} /></tr>
                {g.l.map((l) => {
                  const vac = new Set(l.vacances), abs = new Set([...l.absences, ...l.arrets]);
                  const ecart = l.statut === "fixe" ? l.prevu - (l.du ?? 0) : l.prevu - (l.volume ?? 0);
                  return (
                    <tr key={l.id}>
                      <td className="nom">
                        <div className="n" title={l.nom}>{l.nom}</div>
                        <div className="s">{l.statut === "fixe" ? `Fixe ${l.taux} %` : `Remplaçant · ${hm(l.volume ?? 0)}`}</div>
                      </td>
                      {e.jours.map((j) => {
                        const k = `${l.id}-${j.jour}`;
                        const c = cases.get(k);
                        const po = c?.poste != null ? postes.get(c.poste) : undefined;
                        const sel = selection?.type === "case" && selection.personne === l.id && selection.jour === j.jour;
                        const fs = fautes.get(k);
                        const rdvs = c ? e.rendez_vous.filter((r) => r.jour === j.jour && r.accompagnent.includes(l.id)) : [];
                        const titre = [...rdvs.map((r) => `${r.sorte === "colloque" ? "Colloque" : "Rendez-vous"} ${r.symbole}${r.heure ? ` à ${r.heure.replace(":", " h ")}` : ""}`), c ? `${po?.symbole ?? "Horaire spécial"} · ${hm(c.compte)}` : vac.has(j.jour) ? "Vacances" : abs.has(j.jour) ? "Absent" : "Libre", ...(fs ?? [])].join("\n");
                        return (
                          <td key={j.jour} className={colJour(j)}>
                            <button className={classes("cell", sel && "sel", fs && "faute")} title={titre} onClick={() => onChoisir({ type: "case", personne: l.id, jour: j.jour })}>
                              {c ? (
                                <span className={classes("p", (c.debut !== undefined || c.poste === null) && "mod")} style={couleurTexte(po?.couleur ?? "#475569")}>{po?.symbole ?? "Autre"}</span>
                              ) : vac.has(j.jour) ? <span className="abs">VAC</span> : abs.has(j.jour) ? <span className="abs">ABS</span> : null}
                              {rdvs.length > 0 && <span className="rdv" aria-label="Rendez-vous">✱</span>}
                              {verrous.has(k) && <Lock size={9} className="lock" />}
                            </button>
                          </td>
                        );
                      })}
                      <td className="tot">
                        <div className="strong">{hm(l.prevu)}</div>
                        <div className={classes("tiny", Math.abs(ecart) <= 60 ? "ecart-ok" : ecart > 0 ? "ecart-pos" : "ecart-neg")}>
                          {l.statut === "fixe" ? `dû ${hm(l.du)}` : `voulu ${hm(l.volume ?? 0)}`}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </Fragment>
            ))}
            {e.observations.length > 0 && (
              <>
                <tr className="section-ligne"><td className="nom" style={{ background: "var(--surface-2)" }}>Journée d'observation</td><td colSpan={nbCols - 1} /></tr>
                {[...new Set(e.observations.map((o) => o.nom))].map((nom) => (
                  <tr key={nom}>
                    <td className="nom"><div className="n">{nom}</div><div className="s">vient observer</div></td>
                    {e.jours.map((j) => {
                      const o = e.observations.find((x) => x.nom === nom && x.jour === j.jour);
                      return <td key={j.jour} className={colJour(j)}>{o ? <span className="cell" style={{ cursor: "default" }} title={`Journée d'observation${o.heure ? ` à ${o.heure.replace(":", " h ")}` : ""}`}><span className="p" style={{ background: "var(--surface-2)", color: "var(--ink-2)", border: "1px dashed var(--line, #cbd5e1)" }}>Obs</span></span> : null}</td>;
                    })}
                    <td className="tot" />
                  </tr>
                ))}
              </>
            )}
            {postesInterim.length > 0 && (
              <>
                <tr className="section-ligne"><td className="nom" style={{ background: "var(--surface-2)", color: "var(--danger)" }}>À remplacer (intérim)</td><td colSpan={nbCols - 1} /></tr>
                {postesInterim.map((p) => (
                  <tr key={p.id} className="ligne-interim">
                    <td className="nom"><div className="n">Intérim {p.symbole}</div><div className="s">{e.manques.filter((m) => m.poste === p.id).reduce((s, m) => s + m.nombre, 0)} case(s)</div></td>
                    {e.jours.map((j) => {
                      const n = manques.get(`${p.id}-${j.jour}`);
                      const sel = selection?.type === "manque" && selection.poste === p.id && selection.jour === j.jour;
                      return (
                        <td key={j.jour} className={colJour(j)}>
                          {n ? (
                            <button className={classes("cell", sel && "sel")} title="Cliquer pour savoir pourquoi" onClick={() => onChoisir({ type: "manque", poste: p.id, jour: j.jour })}>
                              <span className="int">{p.symbole}{n > 1 ? ` ×${n}` : ""}</span>
                            </button>
                          ) : null}
                        </td>
                      );
                    })}
                    <td className="tot" />
                  </tr>
                ))}
              </>
            )}
          </tbody>
        </table>
      </div>
      <div className="row-wrap mt-12 small muted ne-pas-imprimer">
        {e.postes.map((p) => <span key={p.id} className="row gap-4"><span className="pastille" style={couleurTexte(p.couleur)}>{p.symbole}</span>{hm(p.compte)}</span>)}
        <span className="row gap-4"><span className="pastille" style={{ background: "var(--weekend)" }}>VAC</span>vacances</span>
        <span className="row gap-4"><Lock size={11} />case bloquée</span>
        <span className="row gap-4"><span style={{ width: 14, height: 14, borderRadius: 4, boxShadow: "inset 0 0 0 2px var(--danger)" }} />faute</span>
        <span>* horaire modifié</span>
        <span className="row gap-4"><b style={{ width: 15, height: 15, borderRadius: "50%", display: "inline-grid", placeItems: "center", fontSize: 11, color: "#fff", background: "#e11d48" }}>✱</b> accompagne un rendez-vous ou un colloque (cliquez la case pour l'heure)</span>
      </div>
    </>
  );
}
