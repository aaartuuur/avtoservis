import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import './style.css';
type Summary={clients:number;cars:number;bays:number;orders:number;roles:string[];statuses:Record<string,number>};
function App(){
 const [data,setData]=useState<Summary|null>(null), [error,setError]=useState('');
 const api='http://127.0.0.1:8000';
 useEffect(()=>{const controller=new AbortController();fetch(`${api}/api/demo/summary`,{signal:controller.signal}).then(r=>{if(!r.ok)throw Error(`API: ${r.status}`);return r.json();}).then(setData).catch(e=>{if(e.name!=='AbortError')setError('Нет соединения с API. Проверьте запуск backend на порту 8000.');});return()=>controller.abort();},[]);
 return <main><p className="label">АВТОСЕРВИС-ОНЛАЙН / С0</p><h1>Окружение для разработки</h1><p className="lead">Проверка связи интерфейса с API и демонстрационной базой.</p>
 {error?<p role="alert">{error}</p>:!data?<p aria-live="polite">Проверяем подключение…</p>:<><section className="stats">{[['Постов',data.bays],['Клиентов',data.clients],['Автомобилей',data.cars],['Нарядов',data.orders]].map(([name,value])=><article key={name}><strong>{value}</strong><span>{name}</span></article>)}</section><h2>Наряды по стадиям</h2><table><thead><tr><th>Стадия</th><th>Количество</th></tr></thead><tbody>{Object.entries(data.statuses).map(([status,count])=><tr key={status}><td>{status}</td><td>{count}</td></tr>)}</tbody></table><p>Три роли в демобазе: клиент, приёмщик, механик. Все сведения вымышлены.</p></>}
 <footer><a href={`${api}/docs`} target="_blank" rel="noreferrer">Документация API</a><a href={`${api}/health`} target="_blank" rel="noreferrer">Проверка API</a></footer></main>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
