<script lang="ts">
	import { theme, toggleTheme } from '#lib/theme';
</script>

<button
	type="button"
	class="theme-toggle"
	onclick={toggleTheme}
	aria-label={$theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
	title={$theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
>
	{#if $theme === 'dark'}
		<!-- sun -->
		<svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true" focusable="false">
			<circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="1.5" />
			<path d="M12 2.5v2.2M12 19.3v2.2M4.22 4.22l1.55 1.55M18.23 18.23l1.55 1.55M2.5 12h2.2M19.3 12h2.2M4.22 19.78l1.55-1.55M18.23 5.77l1.55-1.55" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
		</svg>
	{:else}
		<!-- moon -->
		<svg viewBox="0 0 24 24" width="18" height="18" fill="none" aria-hidden="true" focusable="false">
			<path d="M14.5 3.5a7.5 7.5 0 1 0 6 11.2A6.5 6.5 0 0 1 14.5 3.5Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
		</svg>
	{/if}
</button>

<style>
	.theme-toggle {
		width: 40px;
		height: 40px;
		border-radius: 12px;
		border: 1px solid var(--border);
		background: var(--bg-surface);
		color: var(--text);
		display: inline-flex;
		align-items: center;
		justify-content: center;
		cursor: pointer;
		flex-shrink: 0;
		transition: background-color 0.15s ease, border-color 0.15s ease, transform 0.05s ease;
	}
	.theme-toggle:hover {
		background: var(--bg-surface-2);
	}
	.theme-toggle:active {
		transform: translateY(1px);
	}
	.theme-toggle :global(svg) {
		display: block;
	}
</style>
