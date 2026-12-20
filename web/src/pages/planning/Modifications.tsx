import { useState } from "react";
import { ArrowRight, CheckCircle2, Copy, Loader2 } from "lucide-react";
import { api, attendreTravail } from "../../api";
import { Alerte, Badge, Barre, Bouton, Champ, Modale, useToast } from "../../components/ui";
import type { EtatMois, ListeTipee, Proposition } from "../../types";
import { classes, copier, hm } from "../../util";

export type Genre = "absent" | "besoin" | "presence" | "echange";

export function ChoixJours({ e, valeur, onChange, un }: { e: EtatMois; valeur: number[]; onChange: (v: number[]) => void; un?: boolean }) {
  const decal = e.jours[0]?.js ?? 0;
  const [glisse, setGlisse] = useState<boolean | null>(null);
  const basculer = (j: number, mettre?: boolean) => {
    if (un) { onChange([j]); return; }
    const on = mettre ?? !valeur.includes(j);
    onChange(on ? [...new Set([...valeur, j])].sort((a, b) => a - b) : valeur.filter((x) => x !== j));
  };
  return (
    <div onMouseLeave={() => setGlisse(null)} onMouseUp={() => setGlisse(null)} style={{ userSelect: "none" }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 38px)", gap: 4 }}>
        {["Lu", "Ma", "Me", "Je", "Ve", "Sa", "Di"].map((j) => <div key={j} className="tiny muted strong" style={{ textAlign: "center" }}>{j}</div>)}
        {Array.from({ length: decal }, (_, i) => <div key={`v${i}`} />)}
        {e.jours.map((j) => {
          const on = valeur.includes(j.jour);
          return (
            <button key={j.jour} type="button" title={j.ferie ?? undefined}
              onMouseDown={() => { const v = !on; setGlisse(v); basculer(j.jour, v); }}
              onMouseEnter={() => glisse !== null && !un && basculer(j.jour, glisse)}
              style={{ height: 34, borderRadius: 7, border: "1px solid var(--line-2)", cursor: "pointer", fontWeight: 600,
                background: on ? "var(--primary)" : j.ferie ? "var(--ferie)" : j.weekend ? "var(--weekend)" : "#fff", color: on ? "#fff" : undefined }}>
              {j.jour}
            </button>
          );
        })}
      </div>
      {!un && <div className="tiny muted mt-4">Cliquez ou glissez pour choisir plusieurs jours.</div>}
    </div>
  );
}

export default function Modification({ genre, e, base, onFermer, onEtat }: { genre: Genre; e: EtatMois; base: string; onFermer: () => void; onEtat: (x: EtatMois) => void }) {
  const toast = useToast();
  const [personne, setPersonne] = useState<number | "">("");
  const [personne2, setPersonne2] = useState<number | "">("");
  const [jours, setJours] = useState<number[]>([]);
  const [poste, setPoste] = useState<number | "">("");
  const [nombre, setNombre] = useState(0);
  const [qui, setQui] = useState<"personne" | "referent">("personne");
  const [calcul, setCalcul] = useState<{ fraction: number } | null>(null);
  const [prop, setProp] = useState<{ travail: number; p: Proposition } | null>(null);
  const [tipee, setTipee] = useState<ListeTipee | null>(null);
  const [erreur, setErreur] = useState("");
  const [applique, setApplique] = useState(false);

  const titres: Record<Genre, string> = { absent: "Quelqu'un est absent", besoin: "Plus ou moins de monde un jour", presence: "Quelqu'un doit être là", echange: "Échanger deux personnes" };
  const sous: Record<Genre, string> = {
    absent: "Choisissez la personne et ses jours d'absence. L'appli propose 3 façons de la remplacer, en changeant le moins de cases possible. Aucun motif n'est demandé.",
    besoin: "Certains jours, il faut plus ou moins de monde sur un poste. Exemple : un résident rentre dans sa famille le week-end, il ne faut personne sur son accompagnement. Ou une sortie : il faut 2 personnes au lieu de 1.",
    presence: "Une personne doit travailler un jour précis. Exemple : elle accompagne un résident à un rendez-vous. L'appli s'arrange pour qu'elle soit là, et ajuste le reste. Aucun motif n'est demandé.",
    echange: "Deux personnes échangent leurs journées. L'appli dit tout de suite si la CCT le permet.",
  };

  async function chercher() {
    setErreur("");
    if (!jours.length) { setErreur("Choisissez au moins un jour."); return; }
    if (genre === "echange") {
      if (personne === "" || personne2 === "") { setErreur("Choisissez les deux personnes."); return; }
      try {
        const x = await api.post<EtatMois>(`${base}/echange`, { a: { personne, jour: jours[0] }, b: { personne: personne2, jour: jours[jours.length - 1] } });
        onEtat(x);
        setTipee(x.tipee ?? null);
        setApplique(true);
        const nouvelles = x.fautes.filter((f) => f.personne === personne || f.personne === personne2);
        if (nouvelles.length) setErreur(`Attention : ${nouvelles.map((f) => f.texte).join(" ")} Vous pouvez revenir en arrière dans l'historique.`);
      } catch (x) { setErreur((x as Error).message); }
      return;
    }
    const donnees: Record<string, unknown> = { jours };
    if (genre === "absent") { if (personne === "") { setErreur("Choisissez la personne."); return; } donnees.personne = personne; }
    if (genre === "besoin") { if (poste === "") { setErreur("Choisissez le poste."); return; } donnees.poste = poste; donnees.nombre = nombre; }
    if (genre === "presence") {
      if (qui === "personne") { if (personne === "") { setErreur("Choisissez la personne."); return; } donnees.personne = personne; if (poste !== "") donnees.postes = [poste]; }
      else { if (poste === "") { setErreur("Choisissez l'accompagnement."); return; } donnees.poste = poste; }
    }
    setCalcul({ fraction: 0 });
    try {
      const { travail } = await api.post<{ travail: number }>(`${base}/proposer`, { genre, donnees });
      const p = await attendreTravail<Proposition>(travail, (f) => setCalcul({ fraction: f }));
      setProp({ travail, p });
    } catch (x) { setErreur((x as Error).message); }
    setCalcul(null);
  }

  async function valider(rang: number) {
    if (!prop) return;
    try {
      const x = await api.post<EtatMois>(`${base}/appliquer`, { travail: prop.travail, rang });
      onEtat(x);
      setTipee(x.tipee ?? null);
      setApplique(true);
      toast("Modification appliquée. Le reste du planning n'a pas bougé.");
    } catch (x) { toast((x as Error).message, true); }
  }

  const personnes = e.lignes;
  const accompagnements = e.postes.filter((p) => p.type === "accompagnement");
  const posteChoisi = e.postes.find((p) => p.id === poste);

  if (applique && tipee) {
    return (
      <Modale titre="À recopier dans tipee" sous="Seulement les cases qui changent, et un message prêt pour chaque personne. Rien n'est envoyé par l'appli." onFermer={onFermer} large
        pied={<Bouton variante="primary" onClick={onFermer}>Terminé</Bouton>}>
        {erreur && <div className="mt-8"><Alerte type="warn">{erreur}</Alerte></div>}
        <ListeTipeeVue liste={tipee} />
      </Modale>
    );
  }

  return (
    <Modale titre={titres[genre]} sous={sous[genre]} onFermer={onFermer} large={!!prop}
      pied={prop ? <Bouton onClick={() => setProp(null)}>Changer la demande</Bouton> : <><Bouton onClick={onFermer}>Annuler</Bouton><Bouton variante="primary" chargement={!!calcul} onClick={chercher}>{genre === "echange" ? "Échanger" : "Chercher 3 solutions"}</Bouton></>}>
      {calcul ? (
        <div className="vide"><Loader2 className="spin" size={22} /><div className="mt-8">Le moteur cherche les meilleures réparations, en changeant le moins de cases possible…</div><div className="mt-12" style={{ maxWidth: 320, margin: "12px auto 0" }}><Barre fraction={calcul.fraction} /></div></div>
      ) : prop ? (
        <Solutions p={prop.p} onValider={valider} />
      ) : (
        <div className="grid-2" style={{ alignItems: "start" }}>
          <div className="col gap-16">
            {genre !== "echange" && e.fautes.length > 0 && (
              <Alerte type="warn">Ce planning a déjà {e.fautes.length} faute{e.fautes.length > 1 ? "s" : ""} (onglet « Contrôle »). Tant qu'elles sont là, l'appli ne peut pas proposer de solution propre. Corrigez-les, ou revenez en arrière dans « Historique ».</Alerte>
            )}
            {genre === "presence" && (
              <Champ label="Qui doit être là ?" aide={qui === "referent" ? "Le référent d'un poste = une personne qui connaît bien ce résident. On les coche dans « L'équipe », colonne « Référent·e »." : undefined}>
                <div className="seg" style={{ alignSelf: "flex-start" }}>
                  <button type="button" className={qui === "personne" ? "on" : ""} onClick={() => setQui("personne")}>Une personne précise</button>
                  <button type="button" className={qui === "referent" ? "on" : ""} onClick={() => setQui("referent")}>Le référent d'un poste</button>
                </div>
              </Champ>
            )}
            {(genre === "absent" || genre === "echange" || (genre === "presence" && qui === "personne")) && (
              <Champ label={genre === "echange" ? "Première personne" : genre === "absent" ? "Qui est absent ?" : "Quelle personne ?"}>
                <select className="input" value={personne} onChange={(x) => setPersonne(x.target.value ? Number(x.target.value) : "")}>
                  <option value="">Choisir…</option>
                  {personnes.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
                </select>
              </Champ>
            )}
            {genre === "echange" && (
              <Champ label="Deuxième personne">
                <select className="input" value={personne2} onChange={(x) => setPersonne2(x.target.value ? Number(x.target.value) : "")}>
                  <option value="">Choisir…</option>
                  {personnes.filter((p) => p.id !== personne).map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
                </select>
              </Champ>
            )}
            {genre === "besoin" && (
              <>
                <Champ label="Sur quel poste ?">
                  <select className="input" value={poste} onChange={(x) => { const v = x.target.value ? Number(x.target.value) : ""; setPoste(v); }}>
                    <option value="">Choisir…</option>
                    {e.postes.map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
                  </select>
                </Champ>
                <Champ label="Combien de personnes faut-il ces jours-là ?" aide={posteChoisi ? `D'habitude sur ce poste : ${Object.values(e.besoins[String(posteChoisi.id)] ?? {})[0] ?? 0}.` : "0 = il ne faut personne."}>
                  <div className="seg" style={{ alignSelf: "flex-start" }}>
                    {[0, 1, 2, 3].map((n) => <button key={n} type="button" className={nombre === n ? "on" : ""} onClick={() => setNombre(n)}>{n}</button>)}
                  </div>
                </Champ>
              </>
            )}
            {genre === "presence" && (
              <Champ label={qui === "referent" ? "Pour quel poste ?" : "Sur quel poste ? (facultatif)"} aide={qui === "referent" ? "Ce jour-là, ce poste sera tenu par un de ses référents." : undefined}>
                <select className="input" value={poste} onChange={(x) => setPoste(x.target.value ? Number(x.target.value) : "")}>
                  <option value="">{qui === "referent" ? "Choisir…" : "N'importe lequel"}</option>
                  {(qui === "referent" ? accompagnements : e.postes).map((p) => <option key={p.id} value={p.id}>{p.symbole}</option>)}
                </select>
              </Champ>
            )}
            {erreur && <Alerte type="danger">{erreur}</Alerte>}
          </div>
          <Champ label={genre === "presence" ? "Quel jour ?" : genre === "echange" ? "Quel(s) jour(s) échanger ?" : "Quels jours ?"}>
            <ChoixJours e={e} valeur={jours} onChange={setJours} un={genre === "presence"} />
          </Champ>
        </div>
      )}
    </Modale>
  );
}

function Solutions({ p, onValider }: { p: Proposition; onValider: (rang: number) => void }) {
  const aRemplacer = p.cases_retirees.filter((c) => c.remplace !== false);
  const pasRemplacees = p.cases_retirees.filter((c) => c.remplace === false);
  if (!p.solutions.length) return <Alerte type="warn">L'appli n'a pas trouvé de solution qui respecte toutes les règles. Essayez avec moins de jours, ou changez la case à la main dans la grille.</Alerte>;
  return (
    <div className="col gap-12">
      <div className="row-wrap"><h3 className="grow">{p.titre}</h3></div>
      {aRemplacer.length > 0 && (
        <div className="small muted">{aRemplacer.length} case(s) à remplacer : {aRemplacer.map((c) => `${c.date} ${c.symbole}`).join(" · ")}</div>
      )}
      {pasRemplacees.length > 0 && (
        <div className="small muted">{pasRemplacees.length} case(s) qu'on ne remplace pas, elles restent vides : {pasRemplacees.map((c) => `${c.date} ${c.symbole}`).join(" · ")}</div>
      )}
      {p.genre === "absent" && aRemplacer.length > 0 && (
        <div className="small muted">L'appli prend d'abord un remplaçant. Elle ne déplace un fixe que si aucun remplaçant ne peut.</div>
      )}
      {p.solutions.map((s) => (
        <div key={s.rang} className={classes("solution", s.rang === 1 && "conseillee")}>
          <div className="row">
            <h3>Solution {s.rang}{s.rang === 1 ? " (conseillée)" : ""}</h3>
            {s.fautes === 0 ? <Badge type="ok"><CheckCircle2 size={12} /> 0 faute CCT</Badge> : <Badge type="danger">{s.fautes} faute(s)</Badge>}
            {s.interim > 0 ? <Badge type="warn">{s.interim} case(s) d'intérim dans le mois</Badge> : <Badge type="ok">Pas d'intérim</Badge>}
            <span className="muted small">{s.changements.length} case(s) changée(s)</span>
            <div className="grow" />
            <Bouton variante={s.rang === 1 ? "primary" : undefined} onClick={() => onValider(s.rang)}>Valider la solution {s.rang}</Bouton>
          </div>
          <div>
            {s.changements.map((c, i) => (
              <div key={i} className="chg">
                <span className="num strong">{c.date}</span>
                <span><strong>{c.nom}</strong> <span className="muted">{c.avant ?? "libre"}</span> <ArrowRight size={12} className="fleche" /> <strong>{c.apres ?? "libre"}</strong></span>
                <span />
              </div>
            ))}
            {s.manques.filter((m) => p.cases_retirees.some((r) => r.jour === m.jour)).map((m, i) => (
              <div key={`m${i}`} className="chg"><span className="num strong">{m.date}</span><span className="danger">{m.symbole} en intérim{m.nombre > 1 ? ` (×${m.nombre})` : ""}</span><span /></div>
            ))}
          </div>
          {s.effets.length > 0 && (
            <table className="table small" style={{ background: "var(--surface-2)", borderRadius: 8 }}>
              <tbody>
                {s.effets.map((x) => (
                  <tr key={x.personne}>
                    <td className="strong">{x.nom}</td>
                    <td className="muted">{x.statut === "fixe" ? `fixe ${x.taux} %` : "remplaçant"}</td>
                    <td className="num">{hm(x.avant)} → <strong>{hm(x.apres)}</strong></td>
                    <td className="num muted">{x.statut === "fixe" ? `dû ${hm(x.du)}` : `voulu ${hm(x.volume ?? 0)} · semaine max ${hm(x.semaine_max ?? 0)} · reste ${hm(x.quota_apres ?? 0)} sur l'année`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      ))}
    </div>
  );
}

export function ListeTipeeVue({ liste }: { liste: ListeTipee }) {
  const toast = useToast();
  if (!liste.changements.length) return <Alerte type="info">Aucune case à changer dans tipee.</Alerte>;
  return (
    <div className="col gap-16">
      <table className="table">
        <thead><tr><th>Date</th><th>Personne</th><th>Avant</th><th>Après</th><th>Horaire</th></tr></thead>
        <tbody>
          {liste.changements.map((c, i) => (
            <tr key={i}><td className="num strong">{c.date}</td><td>{c.nom}</td><td className="muted">{c.avant ?? "libre"}</td><td className="strong">{c.apres ?? "libre"}</td><td className="num muted">{c.horaire ?? ""}</td></tr>
          ))}
        </tbody>
      </table>
      <div>
        <h3>Messages prêts à copier</h3>
        <div className="col gap-8 mt-8">
          {liste.messages.map((m) => (
            <div key={m.personne} className="card row" style={{ padding: "10px 12px" }}>
              <span className="grow small">{m.texte}</span>
              <Bouton taille="sm" variante="ghost" icone={<Copy size={14} />} onClick={() => { copier(m.texte); toast("Message copié."); }}>Copier</Bouton>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
