export { EXAMPLES } from './examples'
export { zhTW } from './zh-TW'

export const COMPANY_NAME = 'wez 一句話生網頁'
export const LOBBY_URL = 'http://10.1.1.7:8150'
export const PROMPT_SUFFIX = `

網頁上的文字預設用繁體中文。
圖表一定要畫出資料：自己編 5 到 7 筆合理的範例數值，用 div 畫長條，每根長條用 inline style 指定像素高度（例如 style="height: 120px"），並在旁邊標出數值；不要載入外部圖表函式庫，也不要留空白的圖表區。`

/** 接在 frontmatter 說明之後：讓頁面名稱也用繁體中文。 */
export const FRONTMATTER_SUFFIX = `name: 一定要用繁體中文，例如 name: 請假申請表單。\n\n`

/** annotator iframe 與主頁同源；Vite 開發伺服器 (5173) 時指向後端 7878。 */
export function annotatorOrigin(
	location: Location = document.location
): string {
	if (location.port === '5173') {
		return `${location.protocol}//${location.hostname}:7878`
	}
	return location.origin
}
