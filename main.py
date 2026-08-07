import aiohttp
from vkbottle.bot import Bot, Message
from vkbottle import PhotoMessageUploader
from vkbottle import BaseStateGroup
import requests
import os
import json
import csv
import time
from auth_data import bot_token, parse_token
from keyboards import keyboard
import asyncio
import ssl
import certifi
import aiohttp

ssl_context = ssl.create_default_context(cafile=certifi.where())

vk_parse_token = parse_token

bot = Bot(token=bot_token)

# Создаем загрузчик фотографий для сообщений
photo_uploader = PhotoMessageUploader(bot.api)



@bot.on.message(text="Начать")
async def hi_handler(message: Message):

    await message.answer(f"Приветствую! Это бот, который может собирать новости из нужных вам источников!", keyboard=keyboard)

@bot.on.message(text="Привет")
async def hi_handler(message: Message):
    user_id = message.from_id
    await message.answer(f"Ваш ID: {user_id}")

# Глобальная блокировка (можно разместить перед функцией)
processing_lock = asyncio.Lock()
# Задача, которая будет выполняться каждые 2 минуты
@bot.loop_wrapper.interval(minutes=1)
async def send_periodic_message():
    async with processing_lock:  # <-- Блокируем, пока не завершится текущий запуск

        connector = aiohttp.TCPConnector(ssl=ssl_context)
        async with aiohttp.ClientSession(connector=connector) as session:
            try:
                # Чтение списка групп
                vk_groups_list = []
                with open("vk_groups/vk_groups.csv", mode="r", newline="", encoding="utf-8") as file:
                    reader = csv.reader(file)
                    for row in reader:
                        if row:
                            vk_groups_list.append(row[0])
                print(f"Список групп: {vk_groups_list}")

                for group_id in vk_groups_list:
                    try:
                        print(f"Обработка группы: {group_id}")
                        count = 4

                        # Запрос к API ВКонтакте (используем общую сессию)
                        url = f"https://api.vk.com/method/wall.get?domain={group_id}&count={count}&access_token={vk_parse_token}&v=5.199"
                        async with session.get(url) as resp:
                            src = await resp.json()

                        # Проверяем, есть ли ошибка в ответе от ВК
                        if "error" in src:
                            print(f"Ошибка API для группы {group_id}: {src['error']['error_msg']}")
                            continue

                        # Создаём директорию для группы
                        os.makedirs(f"vk_groups/{group_id}", exist_ok=True)

                        # Сохраняем данные в json файл
                        with open(f"vk_groups/{group_id}/{group_id}.json", "w", encoding="utf-8") as file:
                            json.dump(src, file, indent=4, ensure_ascii=False)

                        # Собираем ID постов
                        posts = src["response"]["items"]
                        fresh_posts_id = [post["id"] for post in posts]
                        print(f"Свежие посты: {fresh_posts_id}")

                        # Создаём CSV файл для хранения ID постов, если его нет
                        csv_path = f"vk_groups/{group_id}/exists_posts_{group_id}.csv"
                        if not os.path.exists(csv_path):
                            with open(csv_path, mode="w", newline="", encoding="utf-8") as file:
                                writer = csv.writer(file)
                                writer.writerow(["ID"])

                        # Читаем существующие ID постов
                        existing_ids = set()
                        with open(csv_path, mode="r", newline="", encoding="utf-8") as file:
                            reader = csv.reader(file)
                            next(reader, None)  # Пропускаем заголовок
                            for row in reader:
                                if row:
                                    existing_ids.add(int(row[0]))
                        print(f"Существующие ID: {existing_ids}")

                        # Находим новые посты
                        new_post_ids = [pid for pid in fresh_posts_id if pid not in existing_ids]
                        print(f"Новые ID: {new_post_ids}")

                        if not new_post_ids:
                            print(f"Новых постов в группе {group_id} нет")
                            continue

                        # Если вложений нет – отправляем только текст
                        await bot.api.messages.send(
                            peer_id=620705707,
                            message=f"Отправляем посты из https://vk.ru/{group_id}",
                            random_id=0
                        )

                        # Загружаем полные объекты новых постов
                        new_posts = [post for post in posts if post["id"] in new_post_ids]

                        # Обрабатываем каждый новый пост
                        successfully_sent_ids = []
                        for post in new_posts:
                            try:
                                post_id = post["id"]
                                post_text = post.get("text", "")
                                post_date = post.get("date", time.time())
                                date_post = time.gmtime(float(post_date))
                                date_post = time.strftime("%B %d %Y", date_post)
                                text_post = f"{post_text}\n{date_post}"

                                attachments = []  # Список вложений

                                # Обработка вложений
                                if "attachments" in post:
                                    for attach in post["attachments"]:
                                        attach_type = attach["type"]

                                        # ---------- ФОТО ----------
                                        if attach_type == "photo":
                                            photo_obj = attach["photo"]
                                            photo_url = None

                                            # Получаем URL фото
                                            if "orig_photo" in photo_obj and "url" in photo_obj["orig_photo"]:
                                                photo_url = photo_obj["orig_photo"]["url"]
                                            elif "sizes" in photo_obj:
                                                sizes = photo_obj["sizes"]
                                                if sizes:
                                                    largest = max(sizes,
                                                                  key=lambda x: x.get("width", 0) * x.get("height", 0))
                                                    photo_url = largest.get("url")

                                            if photo_url is None:
                                                print(f"Не удалось получить URL фото для поста {post_id}")
                                                continue

                                            # Скачиваем фото (используем общую сессию)
                                            try:
                                                async with session.get(photo_url) as img_resp:
                                                    if img_resp.status != 200:
                                                        print(
                                                            f"Не удалось скачать фото {photo_url}, статус {img_resp.status}")
                                                        continue
                                                    image_data = await img_resp.read()

                                                photo_attachment = await photo_uploader.upload(
                                                    file_source=image_data,
                                                    peer_id=620705707
                                                )
                                                if photo_attachment:
                                                    attachments.append(photo_attachment)
                                                else:
                                                    print(f"photo_uploader вернул None для поста {post_id}")
                                            except Exception as e:
                                                print(f"Ошибка при загрузке фото: {e}")
                                                continue

                                        # ---------- ВИДЕО ----------
                                        elif attach_type == "video":
                                            video_obj = attach["video"]
                                            owner_id = video_obj.get("owner_id")
                                            video_id = video_obj.get("id")
                                            access_key = video_obj.get("access_key", "")

                                            if owner_id and video_id:
                                                if access_key:
                                                    video_str = f"video{owner_id}_{video_id}_{access_key}"
                                                else:
                                                    video_str = f"video{owner_id}_{video_id}"
                                                attachments.append(video_str)
                                            else:
                                                print(f"Недостаточно данных для видео в посте {post_id}")

                                # Отправляем сообщение
                                if attachments:
                                    attachments_str = ",".join(attachments)
                                    await bot.api.messages.send(
                                        peer_id=620705707,
                                        message=text_post,
                                        attachment=attachments_str,
                                        random_id=0
                                    )
                                else:
                                    # Если вложений нет – отправляем только текст
                                    await bot.api.messages.send(
                                        peer_id=620705707,
                                        message=text_post,
                                        random_id=0
                                    )

                                # Пост успешно отправлен
                                successfully_sent_ids.append(post_id)
                                print(f"Пост {post_id} успешно отправлен")

                            except Exception as e:
                                print(f"Ошибка при обработке поста {post['id']}: {e}")

                        # Записываем успешно отправленные ID в CSV
                        if successfully_sent_ids:
                            with open(csv_path, mode="a", newline="", encoding="utf-8") as file:
                                writer = csv.writer(file)
                                for pid in successfully_sent_ids:
                                    writer.writerow([pid])
                            print(f"Записаны ID в CSV: {successfully_sent_ids}")

                    except Exception as e:
                        print(f"Ошибка при обработке группы {group_id}: {e}")
                        continue

            except Exception as e:
                print(f"Критическая ошибка в фоновой задаче: {e}")
# 1. Определяем группу состояний
class ParsingState(BaseStateGroup):
  WAITING_FOR_LINK = "waiting_for_link"

# 2. Ловим нажатие кнопки по payload и задаем состояние
@bot.on.message(payload_contains={"command": "set_parsing"})
async def hi_handler(message: Message):
    # Переводим пользователя в состояние ожидания ссылки
    await bot.state_dispenser.set(
        message.peer_id, ParsingState.WAITING_FOR_LINK
    )
    await message.answer("Скопируйте ссылку на сообщество и пришлите в чат)")

# 3. Ловим следующее сообщение пользователя в этом состоянии
@bot.on.message(state=ParsingState.WAITING_FOR_LINK)
async def link_handler(message: Message):
  # Сбрасываем состояние после получения данных
  await bot.state_dispenser.delete(message.peer_id)
  vk_group_id = message.text.split('/')[-1]
  with open(f"vk_groups/vk_groups.csv", mode="a", newline="", encoding="utf-8") as file:
      writer = csv.writer(file)
      # ВАЖНО: оборачиваем переменную в квадратные скобки [ ],
      # чтобы Python понял, что это одна ячейка, а не буквы слова
      writer.writerow([vk_group_id])
  await message.answer(f"Принято! {vk_group_id} добавлен в список для парсинга!")

bot.run_forever()