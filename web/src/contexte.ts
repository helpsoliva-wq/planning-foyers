import { createContext, useContext } from "react";
import type { Maison, Moi } from "./types";

export type CtxApp = { moi: Moi | null; recharger: () => Promise<void> };
export const AppCtx = createContext<CtxApp>({ moi: null, recharger: async () => {} });
export const useApp = () => useContext(AppCtx);

export type CtxMaison = { maison: Maison; setMaison: (m: Maison) => void; recharger: () => Promise<Maison> };
export const MaisonCtx = createContext<CtxMaison | null>(null);
export const useMaison = () => useContext(MaisonCtx)!;
