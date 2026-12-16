import {pageMetadata} from '@/lib/seo';
import DemoClient from './demo-client';
import {redirect} from 'next/navigation';

export const metadata=pageMetadata('Interactive Code Impact Analysis Demo | Nerva X','Try a guided code change impact analysis with dependency paths and regression evidence.','/demo');

export default function Demo(){redirect('/#demo');return <DemoClient/>;}
