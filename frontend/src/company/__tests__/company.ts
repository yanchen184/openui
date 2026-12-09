import { annotatorOrigin, EXAMPLES, PROMPT_SUFFIX, zhTW } from 'company'

function loc(url: string): Location {
	return new URL(url) as unknown as Location
}

describe('company', () => {
	it('points the annotator to the backend when served by vite', () => {
		expect(annotatorOrigin(loc('http://localhost:5173/ai/new'))).toBe(
			'http://localhost:7878'
		)
	})

	it('keeps the annotator on the same origin in production', () => {
		expect(annotatorOrigin(loc('http://10.1.1.7:8769/ai/new'))).toBe(
			'http://10.1.1.7:8769'
		)
	})

	it('asks for Traditional Chinese text', () => {
		expect(PROMPT_SUFFIX).toContain('繁體中文')
	})

	it('ships translated strings and examples', () => {
		expect(zhTW['New UI']).toBe('新網頁')
		expect(EXAMPLES.length).toBeGreaterThan(3)
	})
})
