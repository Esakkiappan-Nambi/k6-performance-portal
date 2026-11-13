
import http from 'k6/http';
import { sleep } from 'k6';

export const options = {
    vus: 3,
    duration: '4s',
};

export default function() {
    let res = http.get('http://127.0.0.1:8000/docs');
    sleep(0.3);
}
