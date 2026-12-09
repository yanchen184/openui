export { EXAMPLES } from './examples'
export { zhTW } from './zh-TW'

export const COMPANY_NAME = 'wez 一句話生網頁'
export const LOBBY_URL = 'http://10.1.1.7:8150'
export const PROMPT_SUFFIX = '\n\n網頁上的文字預設用繁體中文。'

/** annotator iframe 與主頁同源；Vite 開發伺服器 (5173) 時指向後端 7878。 */
export function annotatorOrigin(
	location: Location = document.location
): string {
	if (location.port === '5173') {
		return `${location.protocol}//${location.hostname}:7878`
	}
	return location.origin
}
