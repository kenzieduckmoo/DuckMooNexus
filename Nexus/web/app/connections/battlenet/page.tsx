import type {Metadata} from 'next';
import {BattleNetConnection} from '@/components/battlenet-connection';
export const metadata:Metadata={title:'Connect Battle.net'};
export default function Page(){return <BattleNetConnection/>;}
