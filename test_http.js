
import http from 'k6/http';
import { sleep } from 'k6';

export const options = {
    vus: 1,
    duration: '3s',
};

export default function() {
    let res = http.get('http://127.0.0.1:8000/docs');
    console.log('HTTP_STATUS=' + res.status + ' DURATION=' + res.timings.duration);
    sleep(0.5);
}
