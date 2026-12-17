import {
	checkSite,
	PublishError,
	publishPage,
	type PublishResult,
	type SiteCheck
} from 'api/openui'
import { WEZHTML_ADMIN_URL } from 'company'
import { Check, Lock } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
	SITE_PATTERN,
	suggestNewSite,
	suggestSite,
	type PublishedInfo
} from 'lib/publish'
import { cn } from 'lib/utils'
import { Button } from './ui/button'
import {
	Dialog,
	DialogContent,
	DialogDescription,
	DialogFooter,
	DialogHeader,
	DialogTitle
} from './ui/dialog'
import { Input } from './ui/input'
import { Label } from './ui/label'

const CHECK_DEBOUNCE_MS = 300
const SITE_HOST = new URL(WEZHTML_ADMIN_URL).host

type Step = 'form' | 'update' | 'success'
type SiteState =
	| { kind: 'checking' }
	| { kind: 'error'; message: string }
	| { kind: 'invalid' }
	| { kind: 'result'; check: SiteCheck }

export interface PublishDialogProps {
	open: boolean
	onOpenChange: (open: boolean) => void
	published?: PublishedInfo
	slug?: string
	projectName: string
	username?: string
	version: string
	buildHTML: () => string
	onPublished: (info: PublishedInfo) => void
}

function errorMessage(error: unknown): string {
	return error instanceof Error ? error.message : String(error)
}

async function copyText(text: string): Promise<void> {
	if (navigator.clipboard && window.isSecureContext) {
		await navigator.clipboard.writeText(text)
		return
	}
	// 內網 http 不是 secure context，沒有 navigator.clipboard
	const area = document.createElement('textarea')
	area.value = text
	area.style.position = 'fixed'
	area.style.opacity = '0'
	document.body.append(area)
	area.select()
	document.execCommand('copy')
	area.remove()
}

function useSiteCheck(site: string, enabled: boolean): SiteState {
	const [state, setState] = useState<SiteState>({ kind: 'checking' })
	useEffect(() => {
		if (!enabled) {
			return undefined
		}
		if (!SITE_PATTERN.test(site)) {
			setState({ kind: 'invalid' })
			return undefined
		}
		setState({ kind: 'checking' })
		const controller = new AbortController()
		const timer = setTimeout(() => {
			checkSite(site, controller.signal).then(
				check => setState({ kind: 'result', check }),
				(error: unknown) => {
					if (!controller.signal.aborted) {
						setState({ kind: 'error', message: errorMessage(error) })
					}
				}
			)
		}, CHECK_DEBOUNCE_MS)
		return () => {
			clearTimeout(timer)
			controller.abort()
		}
	}, [site, enabled])
	return state
}

function SiteHint({ state }: { state: SiteState }) {
	const { t } = useTranslation()
	if (state.kind === 'checking') {
		return <p className='text-xs text-muted-foreground'>{t('Checking…')}</p>
	}
	if (state.kind === 'invalid') {
		return (
			<p className='text-xs text-red-600'>
				{t('Use lowercase letters, numbers and hyphens, up to 40')}
			</p>
		)
	}
	if (state.kind === 'error') {
		return <p className='text-xs text-red-600'>{state.message}</p>
	}
	const { status, owner } = state.check
	if (status === 'taken') {
		return (
			<p className='text-xs text-red-600'>
				{t('Taken by {{owner}}, pick another name', { owner })}
			</p>
		)
	}
	return (
		<p className='flex items-center gap-1 text-xs text-emerald-700 dark:text-emerald-400'>
			<Check className='h-3 w-3' />
			{status === 'mine'
				? t('This is your site, publishing will update it')
				: t('Available')}
		</p>
	)
}

function siteReady(state: SiteState): boolean {
	return state.kind === 'result' && state.check.status !== 'taken'
}

export default function PublishDialog({
	open,
	onOpenChange,
	published,
	slug,
	projectName: initialName,
	username,
	version,
	buildHTML,
	onPublished
}: PublishDialogProps) {
	const { t } = useTranslation()
	const [step, setStep] = useState<Step>('form')
	const [site, setSite] = useState('')
	const [projectName, setProjectName] = useState(initialName)
	const [submitting, setSubmitting] = useState(false)
	const [error, setError] = useState<string>()
	const [result, setResult] = useState<PublishResult>()
	const [copied, setCopied] = useState(false)
	const siteState = useSiteCheck(site, open && step === 'form')

	useEffect(() => {
		if (!open) {
			return
		}
		const upToDate = published?.version === version
		setStep(published ? (upToDate ? 'success' : 'update') : 'form')
		setSite(suggestSite(published, slug))
		setProjectName(initialName)
		setError(undefined)
		setResult(
			published && upToDate
				? {
						site: published.site,
						url: published.url,
						uploader: username ?? '',
						updated: false
					}
				: undefined
		)
		setCopied(false)
		// 只在打開時依當下狀態重設表單
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, [open])

	const submit = async (target: string) => {
		setSubmitting(true)
		setError(undefined)
		try {
			const res = await publishPage({
				site: target,
				projectName: projectName.trim(),
				html: buildHTML()
			})
			setResult(res)
			setStep('success')
			onPublished({
				site: res.site,
				url: res.url,
				version,
				at: new Date().toISOString()
			})
		} catch (error_) {
			if (error_ instanceof PublishError && error_.status === 403) {
				setStep('form')
				setSite(target)
			}
			setError(errorMessage(error_))
		} finally {
			setSubmitting(false)
		}
	}

	const sheet =
		'max-sm:bottom-0 max-sm:top-auto max-sm:max-w-none max-sm:translate-y-0 max-sm:rounded-t-2xl max-sm:pb-[max(1.5rem,env(safe-area-inset-bottom))] max-sm:data-[state=closed]:slide-out-to-bottom max-sm:data-[state=open]:slide-in-from-bottom sm:max-w-md'

	return (
		<Dialog open={open} onOpenChange={onOpenChange}>
			<DialogContent
				className={cn(sheet, 'grid-cols-[minmax(0,1fr)] gap-5')}
				data-testid='publish-dialog'
			>
				<div className='mx-auto -mt-2 h-1 w-10 rounded-full bg-muted sm:hidden' />
				{step === 'form' && (
					<>
						<DialogHeader className='text-left'>
							<DialogTitle>{t('Publish to site hosting')}</DialogTitle>
							<DialogDescription>
								{t(
									'Anyone on the intranet can open the URL. You can edit or delete it later in site hosting.'
								)}
							</DialogDescription>
						</DialogHeader>
						<div className='space-y-2'>
							<Label htmlFor='publish-site'>{t('Site name (URL)')}</Label>
							<div className='font-mono flex items-center rounded-md border border-input bg-background pl-3 text-sm focus-within:ring-2 focus-within:ring-ring'>
								<span className='shrink-0 text-muted-foreground'>
									{SITE_HOST}/
								</span>
								<input
									id='publish-site'
									className='h-10 min-w-0 flex-1 bg-transparent pr-3 outline-none'
									value={site}
									maxLength={40}
									autoComplete='off'
									spellCheck={false}
									onChange={e => setSite(e.target.value.trim().toLowerCase())}
								/>
							</div>
							<SiteHint state={siteState} />
						</div>
						<div className='space-y-2'>
							<Label htmlFor='publish-name'>
								{t('Project name (shown in the list)')}
							</Label>
							<Input
								id='publish-name'
								value={projectName}
								maxLength={100}
								onChange={e => setProjectName(e.target.value)}
							/>
						</div>
						<div className='space-y-2'>
							<Label>{t('Publisher')}</Label>
							<div className='flex items-center justify-between rounded-md bg-muted px-3 py-2 text-sm'>
								<span>{username ?? '—'}</span>
								<span className='flex items-center gap-1 text-xs text-muted-foreground'>
									<Lock className='h-3 w-3' />
									{t('Signed-in identity')}
								</span>
							</div>
						</div>
						{error && <p className='text-sm text-red-600'>{error}</p>}
						<DialogFooter className='flex-row justify-end gap-2 space-x-0'>
							<Button variant='outline' onClick={() => onOpenChange(false)}>
								{t('Cancel')}
							</Button>
							<Button
								disabled={!siteReady(siteState) || submitting}
								onClick={() => void submit(site)}
							>
								{submitting ? t('Publishing…') : t('Publish')}
							</Button>
						</DialogFooter>
					</>
				)}
				{step === 'update' && published && (
					<UpdateStep
						published={published}
						version={version}
						submitting={submitting}
						error={error}
						onCancel={() => onOpenChange(false)}
						onUpdate={() => void submit(published.site)}
						onPublishNew={() => {
							setError(undefined)
							setSite(suggestNewSite(published, slug))
							setStep('form')
						}}
					/>
				)}
				{step === 'success' && result && (
					<>
						<div className='flex h-10 w-10 items-center justify-center rounded-full bg-emerald-50 text-emerald-600 dark:bg-emerald-950'>
							<Check className='h-5 w-5' />
						</div>
						<DialogHeader className='text-left'>
							<DialogTitle>
								{result.updated ? t('Updated') : t('Published')}
							</DialogTitle>
							<DialogDescription>
								{t(
									'Version {{version}} is live. Share the URL with colleagues.',
									{
										version
									}
								)}
							</DialogDescription>
						</DialogHeader>
						<div className='flex min-w-0 items-center gap-2 rounded-md border p-2'>
							<span
								className='font-mono min-w-0 flex-1 truncate text-sm text-primary'
								data-testid='publish-url'
							>
								{result.url}
							</span>
							<Button
								size='sm'
								variant='outline'
								onClick={() => {
									copyText(result.url).then(
										() => setCopied(true),
										(error_: unknown) => setError(errorMessage(error_))
									)
								}}
							>
								{copied ? t('Copied') : t('Copy')}
							</Button>
							<Button size='sm' variant='outline' asChild>
								<a href={result.url} target='_blank' rel='noreferrer'>
									{t('Open')}
								</a>
							</Button>
						</div>
						<div className='space-y-1'>
							<a
								className='text-sm font-medium text-primary hover:underline'
								href={WEZHTML_ADMIN_URL}
								target='_blank'
								rel='noreferrer'
							>
								{t('Manage in site hosting →')}
							</a>
							<p className='text-xs text-muted-foreground'>
								{t(
									'Rename, edit online or delete it in site hosting. After regenerating here you can update the same site.'
								)}
							</p>
						</div>
						{error && <p className='text-sm text-red-600'>{error}</p>}
						<DialogFooter className='flex-row justify-end'>
							<Button onClick={() => onOpenChange(false)}>{t('Done')}</Button>
						</DialogFooter>
					</>
				)}
			</DialogContent>
		</Dialog>
	)
}

interface UpdateStepProps {
	published: PublishedInfo
	version: string
	submitting: boolean
	error?: string
	onCancel: () => void
	onUpdate: () => void
	onPublishNew: () => void
}

function UpdateStep({
	published,
	version,
	submitting,
	error,
	onCancel,
	onUpdate,
	onPublishNew
}: UpdateStepProps) {
	const { t } = useTranslation()
	const [choice, setChoice] = useState<'same' | 'new'>('same')
	const publishedAt = new Date(published.at).toLocaleString('zh-TW', {
		month: 'numeric',
		day: 'numeric',
		hour: '2-digit',
		minute: '2-digit'
	})
	const option = (value: 'same' | 'new', title: string, detail: string) => (
		<label
			htmlFor={`publish-choice-${value}`}
			className={cn(
				'grid cursor-pointer grid-cols-[auto_1fr] gap-x-3 rounded-lg border p-3 text-sm transition-colors',
				choice === value && 'border-primary bg-primary/5'
			)}
		>
			<input
				id={`publish-choice-${value}`}
				type='radio'
				name='publish-choice'
				className='row-span-2 mt-1 accent-primary'
				checked={choice === value}
				onChange={() => setChoice(value)}
			/>
			<span className='font-medium'>{title}</span>
			<span className='break-all text-xs text-muted-foreground'>{detail}</span>
		</label>
	)
	return (
		<>
			<DialogHeader className='text-left'>
				<DialogTitle>
					{t('Update {{site}}', { site: published.site })}
				</DialogTitle>
				<DialogDescription>
					{t(
						'The URL stays the same; viewers just reload to see the new version.'
					)}
				</DialogDescription>
			</DialogHeader>
			<div className='flex items-center justify-around rounded-lg bg-muted p-3 text-center text-sm'>
				<div>
					<div className='font-medium'>
						{t('Version')} {published.version}
					</div>
					<div className='text-xs text-muted-foreground'>
						{t('Live')} · {publishedAt}
					</div>
				</div>
				<span aria-hidden>→</span>
				<div>
					<div className='font-medium'>
						{t('Version')} {version}
					</div>
					<div className='text-xs text-muted-foreground'>
						{t('Current page')}
					</div>
				</div>
			</div>
			<div className='space-y-2'>
				{option('same', t('Update the same site'), published.url)}
				{option(
					'new',
					t('Publish as a new site'),
					t('Back to naming; the original site stays')
				)}
			</div>
			<p className='text-xs text-muted-foreground'>
				{t(
					'Only the publisher can update. If the name now belongs to someone else, you will be asked to pick a new one.'
				)}
			</p>
			{error && <p className='text-sm text-red-600'>{error}</p>}
			<DialogFooter className='flex-row justify-end gap-2 space-x-0'>
				<Button variant='outline' onClick={onCancel}>
					{t('Cancel')}
				</Button>
				<Button
					disabled={submitting}
					onClick={choice === 'same' ? onUpdate : onPublishNew}
				>
					{choice === 'same'
						? submitting
							? t('Publishing…')
							: t('Update published site')
						: t('Next')}
				</Button>
			</DialogFooter>
		</>
	)
}
