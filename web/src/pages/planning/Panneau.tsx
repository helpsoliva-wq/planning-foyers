import { useEffect, useState } from "react";
import { Lock, LockOpen, MessageSquareText, X } from "lucide-react";
import { api } from "../../api";
import { Alerte, Bouton, ChampHeure, Chargement, useToast } from "../../components/ui";
import type { EtatMois, Faute } from "../../types";
import { classes, couleurTexte, dateLongue, heure, hm, versMinutes } from "../../util";
import type { Selection } from "./Grille";

type Pourquoi = { texte: string; personnes?: { personne: number; nom: string; raison: string; libre: boolean }[] };

export default function Panneau({ e, base, selection, onFermer, onEtat }: { e: EtatMois; base: string; selection: NonNullable<Selection>; onFermer: () => void; onEtat: (x: EtatMois) => void }) {
  const toast = useToast();
  const [pq, setPq] = useState<Pourquoi | null>(null);
  const [essai, setEssai] = useState<{ poste: number | null; fautes: Faute[] } | null>(null);
  const [charge, setCharge] = useState(false);
  const [special, setSpecial] = useState(false);
  const [deb, setDeb] = useState("08:00");
  const [fin, setFin] = useState("12:00");
  const [pause, setPause] = useState(0);
  const { jour } = selection;
  const an = e.mois.annee, mo = e.mois.mois;

  useEffect(() => {
    setPq(null);
    setEssai(null);
    setSpecial(false);
    const q = selection.type === "case" ? `personne=${selection.personne}` : `poste=${selection.poste}`;
    api.get<Pourquoi>(`${base}/pourquoi?jour=${jour}&${q}`).then(setPq).catch(() => setPq({ texte: "" }));
  }, [base, jour, selection, e.cases]);

  useEffect(() => {
    const k = (ev: KeyboardEvent) => ev.key === "Escape" && onFermer();
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [onFermer]);

  async function poser(personne: number, poste: number | null, force = false, horaire?: { debut: number; fin: number; pause: number }) {
    if (!force && !horaire) {
      setCharge(true);
      try {
        const r = await api.post<{ permis: boolean; fautes: Faute[] }>(`${base}/essayer`, { personne, jour, poste });
        if (!r.permis) { setEssai({ poste, fautes: r.fautes }); setCharge(false); return; }
      } catch (x) { toast((x as Error).message, true); setCharge(false); return; }
    }
    setCharge(true);
    try {
      const x = await api.post<EtatMois>(`${base}/case`, { personne, jour, poste, ...(horaire ?? {}) });
      onEtat(x);
      setEssai(null);
      toast("Case changée. Le contrôle a été refait.");
      if (selection.type === "manque") onFermer();
    } catch (x) { toast((x as Error).message, true); }
    setCharge(false);
  }

  async function basculerVerrou(personne: number, valeur: boolean) {
    await api.post(`${base}/verrous`, { cles: [{ personne, jour }], valeur });
    onEtat({ ...e, verrous: valeur ? [...e.verrous, { personne, jour }] : e.verrous.filter((v) => !(v.personne === personne && v.jour === jour)) });
  }

  if (selection.type === "manque") {
    const po = e.postes.find((p) => p.id === selection.poste)!;
    return (
      <aside className="panneau">
        <div className="panneau-head">
          <div className="grow">
            <div className="muted small cap">{dateLongue(an, mo, jour)}</div>
            <h2>À remplacer : <span className="pastille" style={couleurTexte(po.couleur)}>{po.symbole}</span></h2>
            <div className="muted small">{heure(po.debut)} – {heure(po.fin, true)} · {hm(po.compte)}</div>
          </div>
          <button className="btn btn-ghost icon-btn" onClick={onFermer}><X size={18} /></button>
        </div>
        <div className="panneau-body">
          {!pq ? <Chargement texte="Le contrôle essaie chaque personne…" /> : (
            <>
              <div className="alerte alerte-info"><MessageSquareText size={16} /><div>{pq.texte}</div></div>
              <div>
                <h3>Qui pourrait, et ce qui bloque</h3>
                <table className="table mt-8"><tbody>
                  {(pq.personnes ?? []).map((p) => (
                    <tr key={p.personne}>
                      <td className="strong" style={{ whiteSpace: "nowrap" }}>{p.nom}</td>
                      <td className={classes("small", p.libre ? "ok" : "muted")}>{p.raison}</td>
                      <td className="r">{p.libre && <Bouton taille="sm" chargement={charge} onClick={() => poser(p.personne, po.id)}>Placer</Bouton>}</td>
                    </tr>
                  ))}
                  {(pq.personnes ?? []).length === 0 && <tr><td className="muted">Personne de l'équipe ne fait ce poste.</td></tr>}
                </tbody></table>
              </div>
              {essai && <FautesEssai essai={essai} onForcer={() => undefined} />}
            </>
          )}
        </div>
      </aside>
    );
  }

  const ligne = e.lignes.find((l) => l.id === selection.personne)!;
  const c = e.cases.find((x) => x.personne === ligne.id && x.jour === jour);
  const bloque = e.verrous.some((v) => v.personne === ligne.id && v.jour === jour);
  const postesPossibles = e.postes;
  return (
    <aside className="panneau">
      <div className="panneau-head">
        <div className="grow">
          <div className="muted small cap">{dateLongue(an, mo, jour)}</div>
          <h2>{ligne.nom}</h2>
          <div className="muted small">{ligne.statut === "fixe" ? `Fixe ${ligne.taux} %` : "Remplaçant"} · {hm(ligne.prevu)} prévues</div>
        </div>
        <button className="btn btn-ghost icon-btn" onClick={onFermer}><X size={18} /></button>
      </div>
      <div className="panneau-body">
        {e.rendez_vous.filter((r) => r.jour === jour && r.accompagnent.includes(ligne.id)).map((r) => (
          <Alerte key={`${r.poste}-${r.heure}`} type="ok">
            ✱ {r.sorte === "colloque" ? "Colloque pour" : "Rendez-vous de"} {r.symbole}{r.heure ? ` à ${r.heure.replace(":", " h ")}` : ""} : {ligne.prenom} accompagne.
          </Alerte>
        ))}
        <div className="alerte alerte-info"><MessageSquareText size={16} /><div>{pq ? pq.texte : "…"}</div></div>
        {ligne.remarques && <Alerte type="warn">Remarque : {ligne.remarques}</Alerte>}
        <div>
          <div className="row"><h3 className="grow">Mettre sur</h3>
            <Bouton taille="sm" variante="ghost" icone={bloque ? <Lock size={14} /> : <LockOpen size={14} />} onClick={() => basculerVerrou(ligne.id, !bloque)}>{bloque ? "Bloquée" : "Bloquer"}</Bouton>
          </div>
          <div className="choix-postes mt-8">
            {postesPossibles.map((p) => {
              const sait = true;
              return (
                <button key={p.id} className={classes(c?.poste === p.id && "on")} style={{ color: p.couleur, opacity: sait ? 1 : 0.5 }} disabled={charge} onClick={() => poser(ligne.id, p.id)}>
                  {p.symbole}<small>{heure(p.debut)}–{heure(p.fin)}</small>
                </button>
              );
            })}
            <button className={classes(!c && "on")} disabled={charge} onClick={() => poser(ligne.id, null)}>Libre<small>jour off</small></button>
          </div>
        </div>
        {essai && <FautesEssai essai={essai} onForcer={() => poser(ligne.id, essai.poste, true)} />}
        <div>
          <button className="btn btn-ghost btn-sm" onClick={() => setSpecial((v) => !v)}>{special ? "▾" : "▸"} Horaire réduit ou spécial (formation, poste modifié)</button>
          {special && (
            <div className="col gap-12 mt-8 card" style={{ padding: 12 }}>
              <div className="row">
                <select className="input input-sm" id="poste-special" defaultValue={c?.poste ?? ""}>
                  <option value="">Sans poste (formation…)</option>
                  {e.postes.map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
                </select>
              </div>
              <div className="row">
                <ChampHeure minutes={versMinutes(deb) ?? 480} onChange={(m) => setDeb(heure(m))} />
                <span>→</span>
                <ChampHeure minutes={versMinutes(fin) ?? 720} onChange={(m) => setFin(heure(m))} />
                <select className="input input-sm" value={pause} onChange={(x) => setPause(Number(x.target.value))}>
                  {[0, 30, 45, 60].map((v) => <option key={v} value={v}>{v ? `pause ${v} min` : "sans pause"}</option>)}
                </select>
              </div>
              <Bouton taille="sm" onClick={() => {
                const d = versMinutes(deb), f = versMinutes(fin);
                const sel = (document.getElementById("poste-special") as HTMLSelectElement).value;
                if (d === null || f === null) return;
                poser(ligne.id, sel ? Number(sel) : null, true, { debut: d, fin: f, pause });
              }}>Poser cet horaire (vraies heures comptées)</Bouton>
            </div>
          )}
        </div>
        <div className="card" style={{ padding: 12, background: "var(--surface-2)" }}>
          <div className="small"><strong>Heures :</strong> {ligne.detail}</div>
          {ligne.objectif_detail.map((d) => <div key={d} className="small muted mt-4">{d}</div>)}
        </div>
      </div>
    </aside>
  );
}

function FautesEssai({ essai, onForcer }: { essai: { fautes: Faute[] }; onForcer: () => void }) {
  return (
    <div className="col gap-8">
      <Alerte type="danger">
        <strong>Pas permis :</strong>
        <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>{essai.fautes.map((f, i) => <li key={i}>{f.texte} <span className="muted">({f.source})</span></li>)}</ul>
      </Alerte>
      <div className="row"><span className="muted small grow">Vous pouvez le poser quand même : la case sera marquée en faute et le mois ne pourra pas être validé.</span><Bouton taille="sm" variante="danger" onClick={onForcer}>Poser quand même</Bouton></div>
    </div>
  );
}
