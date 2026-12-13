import { writable, get } from 'svelte/store';

export type Theme = 'light' | 'dark';

export const THEME_KEY = 'gurukul_theme';

function isTheme(value: string | null | undefined): value is Theme {
	return value === 'light' || value === 'dark';
}

function hasWindow(): boolean {
	return typeof window !== 'undefined' && typeof document !== 'undefined';
}

export function getSystemTheme(): Theme {
	if (!hasWindow()) return 'light';
	return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function getPreferredTheme(): Theme {
	if (!hasWindow()) return 'light';
	const stored = localStorage.getItem(THEME_KEY);
	if (isTheme(stored)) return stored;
	// if app.html already set it, trust it
	const fromDom = document.documentElement.dataset.theme;
	if (isTheme(fromDom)) return fromDom;
	return getSystemTheme();
}

function getInitialTheme(): Theme {
	return getPreferredTheme();
}

export const theme = writable<Theme>(getInitialTheme());

export function applyTheme(next: Theme): void {
	if (!hasWindow()) return;
	document.documentElement.dataset.theme = next;
	document.documentElement.style.colorScheme = next;
}

export function setTheme(next: Theme, persist = true): void {
	theme.set(next);
	if (!hasWindow()) return;
	applyTheme(next);
	if (persist) localStorage.setItem(THEME_KEY, next);
}

export function initTheme(): Theme {
	const next = getPreferredTheme();
	theme.set(next);
	if (hasWindow()) applyTheme(next);
	return next;
}

export function toggleTheme(): void {
	const current = get(theme);
	setTheme(current === 'dark' ? 'light' : 'dark');
}
