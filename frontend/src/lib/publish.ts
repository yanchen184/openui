/** 發佈到 wez-html 站台代管用的站名規則；與 wez-html siteRe ^[a-z0-9-]{1,40}$ 一致。 */
export const SITE_PATTERN = /^[a-z0-9-]{1,40}$/
export const SITE_MAX_LENGTH = 40

export interface PublishedInfo {
	site: string
	url: string
	version: string
	at: string
}

export type PublishState = 'none' | 'published' | 'outdated'

/** 把任意字串轉成站名；轉不出任何字元時回空字串。 */
export function toSiteSlug(raw: string): string {
	return raw
		.toLowerCase()
		.replaceAll(/[^a-z0-9-]+/g, '-')
		.replaceAll(/-+/g, '-')
		.replaceAll(/^-|-$/g, '')
		.slice(0, SITE_MAX_LENGTH)
		.replace(/-$/, '')
}

/** page-<YYYYMMDD>-<4 碼>，模型沒給 slug 時使用。 */
export function fallbackSite(
	now: Date = new Date(),
	random: () => number = Math.random
): string {
	const pad = (n: number) => String(n).padStart(2, '0')
	const date = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}`
	const suffix = Array.from({ length: 4 }, () =>
		Math.floor(random() * 36).toString(36)
	).join('')
	return `page-${date}-${suffix}`
}

export function suggestSite(
	published: PublishedInfo | undefined,
	slug: string | undefined
): string {
	if (published) {
		return published.site
	}
	const fromModel = toSiteSlug(slug ?? '')
	return fromModel === '' ? fallbackSite() : fromModel
}

export function publishState(
	published: PublishedInfo | undefined,
	currentVersion: string
): PublishState {
	if (!published) {
		return 'none'
	}
	return published.version === currentVersion ? 'published' : 'outdated'
}

/** 「發佈成另一個新站」的預設站名：與原站同名時加上 -2。 */
export function suggestNewSite(
	published: PublishedInfo,
	slug: string | undefined
): string {
	const base = suggestSite(undefined, slug)
	if (base !== published.site) {
		return base
	}
	return `${base.slice(0, SITE_MAX_LENGTH - 2).replace(/-$/, '')}-2`
}
