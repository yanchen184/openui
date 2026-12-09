import { ChevronDownIcon, GearIcon, PlusIcon } from '@radix-ui/react-icons'
import { COMPANY_NAME } from 'company'
import { useAtom, useAtomValue } from 'jotai'
import { cn } from 'lib/utils'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import { historyAtomFamily, historySidebarStateAtom, uiStateAtom } from 'state'
import Settings from './Settings'
import { Button } from './ui/button'

export default function NavBar() {
	const navigate = useNavigate()
	const { t } = useTranslation()
	const [historyState, setHistoryState] = useAtom(historySidebarStateAtom)
	const params = useParams()
	const id = params.id ?? 'new'
	const item = useAtomValue(historyAtomFamily({ id }))
	const uiState = useAtomValue(uiStateAtom)

	let displayName = `${item.emoji} ${item.name}`
	if (!item.name) {
		if (uiState.rendering) {
			displayName = `⏳ ${t('Rendering...')}`
		} else if (uiState.error) {
			displayName = `⚠️ ${t('Error')}`
		} else {
			displayName = `⚠️ ${t('Unknown Error')}`
		}
	}
	const name = id === 'new' ? COMPANY_NAME : displayName
	return (
		<header
			style={{ zIndex: 10_000 }}
			className='flex h-14 items-center gap-4 border-b bg-background px-4 py-2 md:px-6'
		>
			<nav className='flex flex-col gap-6 text-lg font-medium lg:gap-6'>
				<Button
					className='px-0 hover:bg-transparent'
					variant='ghost'
					onClick={() => {
						setHistoryState(historyState === 'history' ? 'closed' : 'history')
						navigate('/ai/new')
					}}
				>
					<img src='/wez-logo.svg' alt={COMPANY_NAME} className='w-9' />
				</Button>
			</nav>
			<div className='mx-auto hidden w-full items-center md:flex'>
				<div
					className={cn(
						'absolute left-1/2 -translate-x-1/2 transform font-semibold',
						id === 'new' && 'hidden'
					)}
				>
					{name}
					<Button
						variant='ghost'
						size='icon'
						className='-ml-2 hover:bg-transparent'
						onClick={() =>
							setHistoryState(
								historyState === 'versions' ? 'closed' : 'versions'
							)
						}
					>
						<ChevronDownIcon className='h-3 w-3' />
					</Button>
				</div>
			</div>
			<div className='flex w-full items-center justify-end'>
				<Settings
					trigger={
						<Button
							className='mr-2 h-8 w-8 rounded-sm hover:bg-muted/80'
							variant='secondary'
							size='icon'
						>
							<GearIcon className='h-4 w-4' />
						</Button>
					}
				/>

				<Button
					onClick={() => navigate('/ai/new')}
					className='h-8 pl-[0.35rem] pr-3 dark:text-white'
				>
					<PlusIcon className='mr-1 h-5 w-5' />
					{t('New UI')}
				</Button>
			</div>
		</header>
	)
}
