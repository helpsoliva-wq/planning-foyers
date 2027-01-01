export class ErreurApi extends Error {
  statut: number;
  constructor(message: string, statut: number) {
    super(message);
    this.statut = statut;
  }
}

async function requete<T>(methode: string, chemin: string, corps?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api${chemin}`, {
      method: methode,
      headers: corps !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: corps !== undefined ? JSON.stringify(corps) : undefined,
      credentials: "same-origin",
    });
  } catch {
    throw new ErreurApi("L'appli ne répond pas. Vérifiez qu'elle est bien lancée, puis réessayez.", 0);
  }
  if (!r.ok) {
    let message = "Une erreur est survenue.";
    try {
      const j = await r.json();
      if (typeof j.detail === "string") message = j.detail;
    } catch {
      /* réponse sans JSON */
    }
    if (r.status === 401 && chemin !== "/moi" && !chemin.startsWith("/connexion") && !chemin.startsWith("/compte")) {
      window.dispatchEvent(new Event("pf-deconnecte"));
    }
    throw new ErreurApi(message, r.status);
  }
  return r.json() as Promise<T>;
}

export const api = {
  get: <T>(c: string) => requete<T>("GET", c),
  post: <T>(c: string, corps: unknown = {}) => requete<T>("POST", c, corps),
  put: <T>(c: string, corps: unknown) => requete<T>("PUT", c, corps),
  del: <T>(c: string) => requete<T>("DELETE", c),
};

export type Travail<R = unknown> = {
  id: number;
  genre: string;
  etat: "en_cours" | "fini" | "erreur";
  resultat: R | null;
  erreur: string;
  duree_prevue: number;
  ecoule: number;
};

/** Arrête d'attendre un calcul : son résultat sera jeté. */
export const arreterTravail = (id: number) => api.post<Travail>(`/travaux/${id}/arreter`);

/** Attend la fin d'un calcul lancé en arrière-plan, en donnant l'avancement (0 à 1). */
export async function attendreTravail<R>(id: number, avancement?: (f: number, t: Travail<R>) => void): Promise<R> {
  for (;;) {
    const t = await api.get<Travail<R>>(`/travaux/${id}`);
    if (t.etat === "fini") return t.resultat as R;
    if (t.etat === "erreur") throw new ErreurApi(t.erreur || "Le calcul a échoué.", 400);
    avancement?.(Math.min(0.97, t.ecoule / Math.max(1, t.duree_prevue)), t);
    await new Promise((ok) => setTimeout(ok, 700));
  }
}
