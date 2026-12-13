import { writable } from 'svelte/store';

const browser = typeof window !== 'undefined';

export type AuthUser = {
	id: number;
	email: string;
	full_name?: string | null;
	is_active: boolean;
	is_superuser: boolean;
};

export const TOKEN_KEY = 'gurukul_access_token';
export const USER_KEY = 'gurukul_user';

export const authToken = writable<string | null>(null);
export const authUser = writable<AuthUser | null>(null);

function safeJsonParse<T>(value: string | null): T | null {
	if (!value) return null;
	try {
		return JSON.parse(value) as T;
	} catch {
		return null;
	}
}

export function loadAuthFromStorage(): void {
	if (!browser) return;
	authToken.set(localStorage.getItem(TOKEN_KEY));
	authUser.set(safeJsonParse<AuthUser>(localStorage.getItem(USER_KEY)));
}

export function setAuth(token: string, user: AuthUser): void {
	authToken.set(token);
	authUser.set(user);
	if (browser) {
		localStorage.setItem(TOKEN_KEY, token);
		localStorage.setItem(USER_KEY, JSON.stringify(user));
	}
}

export function clearAuth(): void {
	authToken.set(null);
	authUser.set(null);
	if (browser) {
		localStorage.removeItem(TOKEN_KEY);
		localStorage.removeItem(USER_KEY);
	}
}

export function getStoredToken(): string | null {
	if (!browser) return null;
	return localStorage.getItem(TOKEN_KEY);
}
