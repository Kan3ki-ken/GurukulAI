import { writable } from 'svelte/store';

export type Intake = {
	prompt: string;
	files: File[];
};

export const intake = writable<Intake>({ prompt: '', files: [] });

export function setIntake(value: Intake): void {
	intake.set(value);
}

export function takeIntake(): Intake {
	let value: Intake = { prompt: '', files: [] };
	intake.update((current) => {
		value = current;
		return { prompt: '', files: [] };
	});
	return value;
}
