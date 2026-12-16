# Euler. Проверка временных отметок в Ethereum

6 декабря 2026 года. Для трёх транзакций от 13 марта 2023 года сверены хеши, успешные квитанции, принадлежность к блокам и время блоков по Tenderly. Назначение перевода сопоставлено с [хронологией команды Euler](https://euler.finance/blog/war-peace-behind-the-scenes-of-eulers-240m-exploit-recovery).

| Наблюдение | Время UTC | Блок |
| --- | --- | ---: |
| Первое изъятие в хронологии команды | 08:50:59 | 16817996 |
| Одна из транзакций серии, на которую ссылается команда | 09:12:23 | 16818102 |
| Успешный перевод 100 ETH в Tornado Cash | 10:38:11 | 16818526 |

От первого описанного изъятия до наблюдаемого депозита прошло **1 ч 47 мин 12 с** (6432 с). От второй проверенной транзакции прошло **1 ч 25 мин 48 с** (5148 с). В хронологии ссылка на серию, начавшуюся в 08:56:35, ведёт к транзакции с временем 09:12:23. Её нельзя использовать как якорь для начала серии. В трёх квитанциях указаны разные отправители. Чтобы определить первый депозит по всем веткам и время от вывода именно этих 100 ETH, требуется атрибуция промежуточных переводов и проверка более ранних операций. Годовые доли не пересчитаны.

## Сохранённые поля ответов RPC

Ниже оставлены поля, необходимые для проверки времени, статуса и суммы. Хеш запроса — SHA-256 компактного JSON с ключами jsonrpc, id, method, params в этом порядке. Retry-After отсутствовал.

```json
[
  [
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getTransactionByHash",
      "params": [
        "0xc310a0affe2169d1f6feec1c63dbc7f7c62a887fa48795d327d4d2da2d6b111d"
      ],
      "sha256": "d09348ea61168b1709c1389fad39ae8785f4fd7bc04736b3e96bc6420f1224bf",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "hash": "0xc310a0affe2169d1f6feec1c63dbc7f7c62a887fa48795d327d4d2da2d6b111d",
          "blockHash": "0xde714b65354d54e684a95d80a1da7f668e8b2ee6ae8b5779f69ab9e04468b859",
          "blockNumber": "0x1009f4c",
          "from": "0x5f259d0b76665c337c6104145894f4d1d2758b8c",
          "to": "0xebc29199c817dc47ba12e3f86102564d640cbf99",
          "value": "0x0"
        }
      }
    },
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getTransactionReceipt",
      "params": [
        "0xc310a0affe2169d1f6feec1c63dbc7f7c62a887fa48795d327d4d2da2d6b111d"
      ],
      "sha256": "66d882a4cff224641347290fbae0546538e252b9c1e49ee0083198afd32cc9bb",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "transactionHash": "0xc310a0affe2169d1f6feec1c63dbc7f7c62a887fa48795d327d4d2da2d6b111d",
          "blockHash": "0xde714b65354d54e684a95d80a1da7f668e8b2ee6ae8b5779f69ab9e04468b859",
          "blockNumber": "0x1009f4c",
          "status": "0x1",
          "from": "0x5f259d0b76665c337c6104145894f4d1d2758b8c",
          "to": "0xebc29199c817dc47ba12e3f86102564d640cbf99"
        }
      }
    },
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getBlockByHash",
      "params": [
        "0xde714b65354d54e684a95d80a1da7f668e8b2ee6ae8b5779f69ab9e04468b859",
        false
      ],
      "sha256": "2a53d4ac0abd1dd6309097852b0b391076b5d35a19be85dfd9b31d75ae283fdf",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "hash": "0xde714b65354d54e684a95d80a1da7f668e8b2ee6ae8b5779f69ab9e04468b859",
          "number": "0x1009f4c",
          "timestamp": "0x640ee3f3"
        }
      }
    }
  ],
  [
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getTransactionByHash",
      "params": [
        "0x298bde3f9e53f7a5d870f7f5d56ee2f5e41fa25e6eb5e74611ac97025405db55"
      ],
      "sha256": "2bb1cf0c2fb3b42f101eaa5d4718276103fda6a29d7448f6990ee79ad99e62c3",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "hash": "0x298bde3f9e53f7a5d870f7f5d56ee2f5e41fa25e6eb5e74611ac97025405db55",
          "blockHash": "0x27bd43aa4111dac245ee76d24d703853f5c6d7641517edfa19412a6f7fcafe2e",
          "blockNumber": "0x1009fb6",
          "from": "0xb2698c2d99ad2c302a95a8db26b08d17a77cedd4",
          "to": "0x036cec1a199234fc02f72d29e596a09440825f1c",
          "value": "0x0"
        }
      }
    },
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getTransactionReceipt",
      "params": [
        "0x298bde3f9e53f7a5d870f7f5d56ee2f5e41fa25e6eb5e74611ac97025405db55"
      ],
      "sha256": "a1d3051f8eefb941b3d25e44df48ae19f17651e9a820509329b445ab7b68c353",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "transactionHash": "0x298bde3f9e53f7a5d870f7f5d56ee2f5e41fa25e6eb5e74611ac97025405db55",
          "blockHash": "0x27bd43aa4111dac245ee76d24d703853f5c6d7641517edfa19412a6f7fcafe2e",
          "blockNumber": "0x1009fb6",
          "status": "0x1",
          "from": "0xb2698c2d99ad2c302a95a8db26b08d17a77cedd4",
          "to": "0x036cec1a199234fc02f72d29e596a09440825f1c"
        }
      }
    },
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getBlockByHash",
      "params": [
        "0x27bd43aa4111dac245ee76d24d703853f5c6d7641517edfa19412a6f7fcafe2e",
        false
      ],
      "sha256": "28690d393793aac2ede1e273ec9273b4ce3c1493632d75b5cf1ffc633ef3cd8b",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "hash": "0x27bd43aa4111dac245ee76d24d703853f5c6d7641517edfa19412a6f7fcafe2e",
          "number": "0x1009fb6",
          "timestamp": "0x640ee8f7"
        }
      }
    }
  ],
  [
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getTransactionByHash",
      "params": [
        "0x4e6e4631f3f128d2fb0e8613e868c200da8439cb6e6367288b3569a257d63f5c"
      ],
      "sha256": "8dfd7c572e08509b4c6329e63d04e9c68e1dddd18dfeb5f8e65d9b3e087e4385",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "hash": "0x4e6e4631f3f128d2fb0e8613e868c200da8439cb6e6367288b3569a257d63f5c",
          "blockHash": "0x486d319156728ac0e189626d58f6a7f7c0b068b480a78d9b3ab7211549db14a3",
          "blockNumber": "0x100a15e",
          "from": "0xc66dfa84bc1b93df194bd964a41282da65d73c9a",
          "to": "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b",
          "value": "0x56bc75e2d63100000"
        }
      }
    },
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getTransactionReceipt",
      "params": [
        "0x4e6e4631f3f128d2fb0e8613e868c200da8439cb6e6367288b3569a257d63f5c"
      ],
      "sha256": "0d07ef3bd6218aac189a7289429e591ad68cf4191f87be6cc9fe050a77a795e7",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "transactionHash": "0x4e6e4631f3f128d2fb0e8613e868c200da8439cb6e6367288b3569a257d63f5c",
          "blockHash": "0x486d319156728ac0e189626d58f6a7f7c0b068b480a78d9b3ab7211549db14a3",
          "blockNumber": "0x100a15e",
          "status": "0x1",
          "from": "0xc66dfa84bc1b93df194bd964a41282da65d73c9a",
          "to": "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b"
        }
      }
    },
    {
      "url": "https://gateway.tenderly.co/public/mainnet",
      "method": "eth_getBlockByHash",
      "params": [
        "0x486d319156728ac0e189626d58f6a7f7c0b068b480a78d9b3ab7211549db14a3",
        false
      ],
      "sha256": "022b46c06bd0ec649f1ca11131ec2b327877462120d3f068ca91eabedc6cf1fc",
      "retry_after": null,
      "response": {
        "id": 1,
        "jsonrpc": "2.0",
        "result": {
          "hash": "0x486d319156728ac0e189626d58f6a7f7c0b068b480a78d9b3ab7211549db14a3",
          "number": "0x100a15e",
          "timestamp": "0x640efd13"
        }
      }
    }
  ]
]
```
