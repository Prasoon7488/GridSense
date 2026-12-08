import { createContext, useContext } from "react";

export const Permissions = createContext<readonly string[]>([]);
export const usePermission = (permission:string) => useContext(Permissions).includes(permission);
