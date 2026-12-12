from abc import ABC, abstractmethod


class BaseLeaveService(ABC):
    @abstractmethod
    def get_requests(self, user, filters=None):
        raise NotImplementedError

    @abstractmethod
    def create_request(self, user, data):
        raise NotImplementedError
