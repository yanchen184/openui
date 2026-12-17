import {
	fallbackSite,
	publishState,
	SITE_PATTERN,
	suggestNewSite,
	suggestSite,
	toSiteSlug
} from 'lib/publish'
import { parseMarkdown } from 'lib/markdown'

describe('publish helpers', () => {
	it('turns model output into a valid site name', () => {
		expect(toSiteSlug('Meeting Room_Booking!')).toBe('meeting-room-booking')
		expect(toSiteSlug('--a--b--')).toBe('a-b')
		expect(toSiteSlug('會議室')).toBe('')
		const long = toSiteSlug(`${'a'.repeat(39)}-bcd`)
		expect(long).toBe('a'.repeat(39))
		expect(SITE_PATTERN.test(long)).toBe(true)
	})

	it('builds page-<date>-<4 chars> as fallback', () => {
		const site = fallbackSite(new Date(2026, 11, 17), () => 0.5)
		expect(site).toBe('page-20261217-iiii')
		expect(SITE_PATTERN.test(fallbackSite())).toBe(true)
	})

	it('prefers the published site, then the slug, then the fallback', () => {
		const published = { site: 'mine', url: 'u', version: '0', at: '' }
		expect(suggestSite(published, 'other')).toBe('mine')
		expect(suggestSite(undefined, 'Leave Form')).toBe('leave-form')
		expect(suggestSite(undefined, '請假')).toMatch(/^page-\d{8}-[a-z0-9]{4}$/)
	})

	it('suggests a different name when publishing as a new site', () => {
		const published = { site: 'leave-form', url: 'u', version: '0', at: '' }
		expect(suggestNewSite(published, 'Leave Form')).toBe('leave-form-2')
		expect(suggestNewSite(published, 'other')).toBe('other')
		const long = { ...published, site: 'a'.repeat(40) }
		const next = suggestNewSite(long, 'a'.repeat(40))
		expect(next).toBe(`${'a'.repeat(38)}-2`)
		expect(SITE_PATTERN.test(next)).toBe(true)
	})

	it('reports publish state against the current version', () => {
		const published = { site: 's', url: 'u', version: '0', at: '' }
		expect(publishState(undefined, '0')).toBe('none')
		expect(publishState(published, '0')).toBe('published')
		expect(publishState(published, '2')).toBe('outdated')
	})

	it('reads slug from frontmatter', () => {
		const md =
			'---\nname: 請假表單\nemoji: 📝\nslug: leave-form\n---\n\n<div>hi</div>'
		expect(parseMarkdown(md).slug).toBe('leave-form')
		expect(parseMarkdown('<div>hi</div>').slug).toBeUndefined()
	})
})
