import traceback
from app import app

if __name__ == '__main__':
    with app.test_client() as client:
        try:
            response = client.get('/ledger')
            print('Status:', response.status_code)
            print('Response:', response.data.decode('utf-8'))
        except Exception as e:
            print('Exception:', e)
            traceback.print_exc()