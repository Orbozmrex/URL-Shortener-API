from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, cast, Date, tuple_
from ..database.models import Url, Visit
from ..schemas.url import Url as Url_schema, UrlUpdate
from redis.asyncio import Redis
import orjson
from collections import defaultdict

class UrlRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_code(self, short_code):
        stmt = select(Url).where(Url.token == short_code)
        url = await self.session.scalar(stmt)
        return url
    
    async def create(self, owner_id, url, short_code, expires_at):
        new_url = Url(token=short_code, url=str(url), owner_id=owner_id, expires_at=expires_at)
        self.session.add(new_url)
        await self.session.commit()
        await self.session.refresh(new_url)
        return new_url

    async def update(self, url: Url, update_data: UrlUpdate):
        update_data = update_data.model_dump(exclude_unset=True)

        #dynamically updates model attributes
        for key, value in update_data.items():
            #converts url: AnyHttpUrl to string
            if hasattr(value, 'unicode_string'):  
                value = str(value)

            setattr(url, key, value)
        
        await self.session.commit()
        return url

    async def deactivate(self, url: Url):
        url.is_active = False
        await self.session.commit()
        return url
        
    async def add_visit(self, short_code, os, browser, url: Url | None = None):
        if url is None:
            stmt = select(Url).where(Url.token == short_code)
            url = await self.session.scalar(stmt)

        self.session.add(Visit(url_id=url.id, os=os, browser=browser))
        await self.session.commit()

    async def get_stats(self, url: Url):
        subq = select(cast(Visit.visited_at, Date).label('day'), Visit.os, Visit.browser).where(Visit.url_id == url.id).subquery()

        stmt = select(subq.c.day, 
                      subq.c.os, 
                      subq.c.browser, 
                      func.count().label('count'),
                      ).group_by(
                          func.grouping_sets(
                              tuple_(subq.c.day, subq.c.os), 
                              tuple_(subq.c.day, subq.c.browser), 
                              tuple_(subq.c.os,), 
                              tuple_(subq.c.browser,)
                            )
                        )

        result = await self.session.execute(stmt)

        url_model = Url_schema.model_validate(url)
        data = url_model.model_dump()

        days_map = defaultdict(lambda: {"visits": 0, "os": {}, "browser": {}})
        os = {}
        browser = {}
        total_visits = 0

        for row in result.all():
            if row.day is not None:
                day_str = str(row.day)
                if row.os is not None:
                    days_map[day_str]["os"][row.os] = row.count
                    days_map[day_str]["visits"] += row.count
                    total_visits += row.count
                elif row.browser is not None:
                    days_map[day_str]["browser"][row.browser] = row.count
            else:
                if row.os is not None:
                    os[row.os] = row.count
                elif row.browser is not None:
                    browser[row.browser] = row.count

        days = [{"day": day, **stats} for day, stats in sorted(days_map.items())]

        data["visits"] = {
            "total": total_visits,
            "days": days,
            "os": os,
            "browser": browser,
        }
        return data

class UrlCachedRepository:
    def __init__(self, redis: Redis):
        self.redis = redis

    async def get(self, name: str):
        data = await self.redis.get(name)
        if data is None:
            return None
        return orjson.loads(data)

    async def set(self, key: str, value: str | dict, ex: int):
        await self.redis.set(name=key, value=orjson.dumps(value), ex=ex)

    async def delete(self, key: str):
        await self.redis.delete(key)